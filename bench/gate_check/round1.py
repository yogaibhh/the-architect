"""Round 1: used to find weak spots in the gate, so its score says little about new code."""

from run import BROKEN, GOOD, Case, Repo

REPOS = [
    Repo("boltons", "https://github.com/mahmoud/boltons", "d31d821d56", is_app=False),
    Repo("sqlparse", "https://github.com/andialbrecht/sqlparse", "7d5bbe3", is_app=False),
    Repo(
        "mkdocs",
        "https://github.com/mkdocs/mkdocs",
        "2862536793",
        is_app=True,
        tests=("-o", "python_files=*_tests.py", "mkdocs/tests"),
    ),
]

JSON, SETS, URLS = "boltons/jsonutils.py", "boltons/setutils.py", "boltons/urlutils.py"
ECO, CACHE, TIME = "boltons/ecoutils.py", "boltons/cacheutils.py", "boltons/timeutils.py"
SQL, CASING = "sqlparse/sql.py", "sqlparse/filters/tokens.py"
REINDENT = "sqlparse/filters/reindent.py"
BASE, OPTIONS = "mkdocs/config/base.py", "mkdocs/config/config_options.py"

CUR_POS = "                self._cur_pos = fo.tell()\n"
SEEK = """
import io
from boltons.jsonutils import JSONLIterator
text = "".join('{"n": %d}\\n' % n for n in range(9))
print([list(JSONLIterator(io.StringIO(text), rel_seek=r)) for r in (0.3, 0.5, 0.77)])
"""
NORM = "_norm_args_typeerror ~ _norm_args_notimplemented"
NORM_START, NORM_END = "def _norm_args_typeerror(other):", "class _ComplementSet:"
NORM_TEXT = '''def _norm_args_notimplemented(other):
    \'\'\'normalize args and return NotImplemented (for overloaded operators)\'\'\'
    if type(other) in (set, frozenset):
        return other, None
    if type(other) is _ComplementSet:
        return other._included, other._excluded
    return NotImplemented, None


def _norm_args_typeerror(other):
    \'\'\'normalize args and raise type-error if there is a problem\'\'\'
    inc, exc = _norm_args_notimplemented(other)
    if inc is NotImplemented:
        raise TypeError('argument must be another set or complement(set)')
    return inc, exc


'''
NORM_WITNESS = """
from boltons.setutils import complement
def attempt(f):
    try: return repr(f())
    except Exception as e: return type(e).__name__
c = complement({1, 2})
print(attempt(lambda: c.isdisjoint(complement({2, 3}))), attempt(lambda: c.isdisjoint(set())), attempt(lambda: c.issubset(complement({1}))), attempt(lambda: c.symmetric_difference(complement({2, 3}))), attempt(lambda: c.symmetric_difference([1])), attempt(lambda: c | {1}))
"""
SHELL = "_args2sh ~ args2sh"
SHELL_START = "_find_sh_unsafe = re.compile("
SHELL_END = "def _args2cmd(args, sep=' '):"
SHELL_WITNESS = """
from boltons.ecoutils import _escape_shell_args as e
print([e(a, sep=s, style='sh') for a in (['a', "b'c", ''], ['x y', '-f']) for s in (' ', ',')])
"""
LRU = "LRI.__getitem__ ~ LRU.__getitem__"
LRU_WITNESS = """
from boltons.cacheutils import LRI, LRU
out = []
for kind in (LRI, LRU):
    c = kind(max_size=2); c['a'] = 1; c['b'] = 2; c['a']; c['c'] = 3
    out.append((sorted(c), c.hit_count, c.miss_count))
print(out)
"""
LRU_START = '''    def __getitem__(self, key):
        with self._lock:
            try:
                link = self._get_link_and_move_to_front_of_ll(key)'''
ITER = "IndexedSet.iter_intersection ~ IndexedSet.iter_difference"
ITER_WITNESS = """
from boltons.setutils import IndexedSet as S
s = S([1, 2, 3, 4])
print(list(s.iter_intersection([2, 4], {4, 2, 9})), list(s.iter_difference(iter([2, 1]))), list(s.iter_difference()), iter(s.iter_difference([1])) is not None)
"""


def iter_text(prepare: str) -> str:
    return f'''    def _iter_where(self, others, wanted):
{prepare}        for k in self:
            if all((k in other) is wanted for other in others):
                yield k

    def iter_intersection(self, *others):
        "iter_intersection(*others) -> iterate over elements also in others"
        return self._iter_where(others, True)

    def intersection(self, *others):
        "intersection(*others) -> get a set with overlap of this and others"
        if len(others) == 1:
            other = self._as_container(others[0])
            return self.from_iterable(k for k in self if k in other)
        return self.from_iterable(self.iter_intersection(*others))

    def iter_difference(self, *others):
        "iter_difference(*others) -> iterate over elements not in others"
        return self._iter_where(others, False)

'''


def iter_edit(prepare: str) -> tuple[str, ...]:
    start, end = "    def iter_intersection(self, *others):", "    def difference(self, *others):"
    return (SETS, start, end, iter_text(prepare))


WITHIN = "Token.within ~ Token.has_ancestor"
WITHIN_WITNESS = """
import sqlparse
from sqlparse import sql
f = sqlparse.parse('select foo(bar)')[0].tokens[-1]
f = f if isinstance(f, sql.Function) else f.tokens[0]
print(type(f).__name__, f.within(sql.Function), f.tokens[-1].within(sql.Function), f.has_ancestor(f), f.tokens[0].has_ancestor(f))
"""


def within_edits(first: str) -> tuple[tuple[str, ...], ...]:
    loop = "        parent = self.parent\n        while parent:\n            if {}:\n"
    loop += "                return True\n            parent = parent.parent\n        return False\n"
    ancestors = f'''    def _ancestors(self):
        parent = {first}
        while parent:
            yield parent
            parent = parent.parent

    def within(self, group_cls):'''
    return (
        (SQL, loop.format("isinstance(parent, group_cls)"),
         "        return any(isinstance(p, group_cls) for p in self._ancestors())\n"),
        (SQL, loop.format("parent == other"),
         "        return any(p == other for p in self._ancestors())\n"),
        (SQL, "    def within(self, group_cls):", ancestors),
    )  # fmt: skip


CASE = "_CaseFilter.process ~ IdentifierCaseFilter.process"
CASE_WITNESS = """
from sqlparse import tokens as T
from sqlparse.filters.tokens import IdentifierCaseFilter, KeywordCaseFilter
s = [(T.Name, 'a'), (T.Name, ' "b"'), (T.String.Symbol, '"c"'), (T.Keyword, 'from')]
print(list(IdentifierCaseFilter('upper').process(s)), list(KeywordCaseFilter('upper').process(s)))
"""


def case_edits(condition: str) -> tuple[tuple[str, ...], ...]:
    return (
        (CASING, """    def process(self, stream):
        for ttype, value in stream:
            if ttype in self.ttype:
""", """    def _applies(self, ttype, value):
        return ttype in self.ttype

    def process(self, stream):
        for ttype, value in stream:
            if self._applies(ttype, value):
"""),
        (CASING, """    def process(self, stream):
        for ttype, value in stream:
            if ttype in self.ttype and value.strip()[0] != '"':
                value = self.convert(value)
            yield ttype, value
""", f"""    def _applies(self, ttype, value):
        return super()._applies(ttype, value) and {condition}
"""),
    )  # fmt: skip


HOOKS = "Config._pre_validate ~ Config._post_validate"
HOOKS_START = "    def _pre_validate(self) -> tuple[ConfigErrors, ConfigWarnings]:"
HOOKS_END = "    def validate(self) -> tuple[ConfigErrors, ConfigWarnings]:"
HOOKS_WITNESS = """
from mkdocs.config.base import BaseConfigOption, LegacyConfig, ValidationError
class Bad(BaseConfigOption):
    def pre_validation(self, config, key_name): raise ValidationError('pre ' + key_name)
    def post_validation(self, config, key_name): raise ValidationError('post ' + key_name)
c = LegacyConfig((('a', Bad()), ('b', Bad())))
print([str(e) for _, e in c._pre_validate()[0]], [str(e) for _, e in c._post_validate()[0]])
"""


def hooks_text(ending: str) -> str:
    return f"""    def _run_hooks(self, name: str) -> tuple[ConfigErrors, ConfigWarnings]:
        failed: ConfigErrors = []
        warnings: ConfigWarnings = []

        for key, config_option in self._schema:
            try:
                getattr(config_option, name)(self, key_name=key)
                warnings.extend((key, w) for w in config_option.warnings)
                config_option.reset_warnings()
            except ValidationError as e:
                failed.append((key, e))
{ending}
        return failed, warnings

    def _pre_validate(self) -> tuple[ConfigErrors, ConfigWarnings]:
        return self._run_hooks('pre_validation')

    def _post_validate(self) -> tuple[ConfigErrors, ConfigWarnings]:
        return self._run_hooks('post_validation')

"""


ITEMS = "DictOfItems.__init__ = ListOfItems.__init__"
ITEMS_INIT = """    def __init__(self, option_type: BaseConfigOption[T], default=None) -> None:
        super().__init__()
        self.default = default
        self.option_type = option_type
        self.option_type.warnings = self.warnings

"""
ITEMS_WITNESS = """
from mkdocs.config import config_options as c
l, d = c.ListOfItems(c.Type(int), default=[]), c.DictOfItems(c.Type(int))
print(str(l)[:20], str(d)[:20], l.default, d.default, l.option_type.warnings is l.warnings, l.validate([1]), d.validate({'a': 1}))
"""

CASES = [
    Case("B1", "boltons", "JSONLIterator._init_rel_seek._cur_pos", GOOD,
         "remove one of two assignments to an attribute that nothing reads",
         ((JSON, CUR_POS, ""),), SEEK, line=212),
    Case("B2", "boltons", "JSONLIterator._init_rel_seek._cur_pos", BROKEN,
         "remove the assignment and the call above it, which skips half lines",
         ((JSON, "                self._align_to_newline()\n" + CUR_POS, ""),), SEEK, line=212),
    Case("B3", "boltons", NORM, GOOD, "one helper calls the other",
         ((SETS, NORM_START, NORM_END, NORM_TEXT),), NORM_WITNESS),
    Case("B4", "boltons", NORM, BROKEN, "the shared helper mixes up None and NotImplemented",
         ((SETS, NORM_START, NORM_END, NORM_TEXT.replace("if inc is NotImplemented", "if not inc")),),
         NORM_WITNESS),
    Case("B5", "boltons", "OrderedMultiDict", GOOD,
         "delete a copied class that the next lines replace with the original",
         ((URLS, "from collections.abc import KeysView", "\ntry:\n    # try to import the built-in", ""),
          (URLS, "    # try to import the built-in one anyways\n", ""),
          (URLS, "    from .dictutils import OrderedMultiDict\nexcept ImportError:\n    pass\n",
           "    from .dictutils import OrderedMultiDict\nexcept ImportError:\n    OrderedMultiDict = dict\n")),
         "from boltons import urlutils as u, dictutils as d\n"
         "print(u.OMD is d.OrderedMultiDict, u.URL('http://a/?b=1&b=2').query_params)"),
    Case("B6", "boltons", SHELL, BROKEN, "use the original, which treats sep differently",
         ((ECO, SHELL_START, SHELL_END, "from boltons.strutils import args2sh as _args2sh\n\n\n"),
          (ECO, "import re\n", "")),
         SHELL_WITNESS),
    Case("B7", "boltons", SHELL, GOOD, "replace the copy with the standard library",
         ((ECO, SHELL_START, SHELL_END,
           "def _args2sh(args, sep=' '):\n    return ' '.join(shlex.quote(arg) for arg in args)\n\n\n"),
          (ECO, "import re\n", ""), (ECO, "import random\n", "import random\nimport shlex\n")),
         SHELL_WITNESS),
    Case("B8", "boltons", SHELL, BROKEN, "same as B7 but empty arguments get lost",
         ((ECO, SHELL_START, SHELL_END,
           "def _args2sh(args, sep=' '):\n    return ' '.join(shlex.quote(arg) for arg in args if arg)\n\n\n"),
          (ECO, "import re\n", ""), (ECO, "import random\n", "import random\nimport shlex\n")),
         SHELL_WITNESS),
    Case("B9", "boltons", LRU, BROKEN, "inherit the parent's method, so LRU acts like LRI",
         ((CACHE, LRU_START, "### Cached decorator", "    pass\n\n\n"),), LRU_WITNESS),
    Case("B10", "boltons", LRU, GOOD, "move the only different step into its own method",
         ((CACHE, "                link = self._link_lookup[key]\n            except KeyError:\n"
           "                self.miss_count += 1\n                if self.on_miss is None:\n"
           "                    raise\n",
           "                link = self._find_link(key)\n            except KeyError:\n"
           "                self.miss_count += 1\n                if self.on_miss is None:\n"
           "                    raise\n"),
          (CACHE, LRU_START, "### Cached decorator",
           "    def _find_link(self, key):\n"
           "        return self._get_link_and_move_to_front_of_ll(key)\n\n\n"),
          (CACHE, "    def __getitem__(self, key):\n        with self._lock:\n            try:\n"
           "                link = self._find_link(key)",
           "    def _find_link(self, key):\n        return self._link_lookup[key]\n\n"
           "    def __getitem__(self, key):\n        with self._lock:\n            try:\n"
           "                link = self._find_link(key)")),
         LRU_WITNESS),
    Case("B11", "boltons", ITER, GOOD, "one generator with a flag",
         (iter_edit("        others = [self._as_container(other) for other in others]\n"),),
         ITER_WITNESS),
    Case("B12", "boltons", ITER, BROKEN, "same as B11 but one-shot iterators run empty",
         (iter_edit(""),), ITER_WITNESS),
    Case("B13", "boltons", "strpdate", BROKEN, "remove a public function of a library",
         ((TIME, "def strpdate(string, format):", "def daterange(", ""),),
         "from boltons.timeutils import strpdate\nprint(strpdate('2016-02-14', '%Y-%m-%d'))"),
    Case("S1", "sqlparse", "Identifier.get_typecast.marker", GOOD, "rename an unused name to _",
         ((SQL, "midx, marker = self.token_next_by(m=(T.Punctuation, '::'))",
           "midx, _ = self.token_next_by(m=(T.Punctuation, '::'))"),),
         "import sqlparse\nprint(sqlparse.parse('select a::int')[0].tokens[-1].get_typecast())"),
    Case("S2", "sqlparse", CASE, GOOD, "move the only different condition into its own method",
         case_edits("value.strip()[0] != '\"'"), CASE_WITNESS),
    Case("S3", "sqlparse", CASE, BROKEN, "same as S2 without strip()",
         case_edits("value[0] != '\"'"), CASE_WITNESS),
    Case("S4", "sqlparse", WITHIN, GOOD, "share the walk to the root",
         within_edits("self.parent"), WITHIN_WITNESS),
    Case("S5", "sqlparse", WITHIN, BROKEN, "same as S4 but the walk starts one step too early",
         within_edits("self"), WITHIN_WITNESS),
    Case("S6", "sqlparse", "Comment.is_multiline", BROKEN, "remove a public method of a library",
         ((SQL, '    """A comment."""\n\n    def is_multiline(self):\n        return self.tokens and '
           'self.tokens[0].ttype == T.Comment.Multiline\n', '    """A comment."""\n'),),
         "from sqlparse import sql\nprint(callable(sql.Comment.is_multiline))"),
    Case("S7", "sqlparse", "ReindentFilter._process_function", BROKEN,
         "remove a method that is only called through a name built at runtime",
         ((REINDENT, "    def _process_function(self, tlist):", "    def _process_identifierlist", ""),),
         "import sqlparse\nprint(repr(sqlparse.format('select foo(a, bbbbbb, cccc), "
         "row_number() over (partition by a, b) from t', reindent=True, wrap_after=20)))"),
    Case("M1", "mkdocs", "reload_help", GOOD, "remove a text that nothing shows",
         (("mkdocs/__main__.py", 'reload_help = "Enable the live reloading in the development '
           'server (this is the default)"\nno_', "no_"),),
         "from mkdocs.__main__ import cli\nprint(sorted(cli.commands))"),
    Case("M2", "mkdocs", "LiveReloadServer.daemon_threads", BROKEN,
         "remove a setting that a parent class reads",
         (("mkdocs/livereload/__init__.py", "    daemon_threads = True\n", ""),),
         "from mkdocs.livereload import LiveReloadServer as L\nprint(L.daemon_threads)"),
    Case("M3", "mkdocs", "MkDocsConfig.copyright", BROKEN, "remove an option that users set",
         (("mkdocs/config/defaults.py", "    copyright = c.", "    google_analytics", ""),),
         "from mkdocs.config.defaults import MkDocsConfig as M\n"
         "c = M(); c.load_dict({'site_name': 'x', 'copyright': 'me'}); print(c.validate()[1])"),
    Case("M4", "mkdocs", HOOKS, GOOD, "share the loop",
         ((BASE, HOOKS_START, HOOKS_END, hooks_text("")),), HOOKS_WITNESS),
    Case("M5", "mkdocs", HOOKS, BROKEN, "same as M4 but it stops at the first error",
         ((BASE, HOOKS_START, HOOKS_END, hooks_text("                break\n")),), HOOKS_WITNESS),
    Case("M6", "mkdocs", ITEMS, GOOD, "move __init__ to a shared parent",
         ((OPTIONS, "class ListOfItems(Generic[T], BaseConfigOption[List[T]]):",
           "class _ItemsOption(BaseConfigOption[T]):\n    def __init__(self, option_type: "
           "BaseConfigOption, default=None) -> None:\n        super().__init__()\n"
           "        self.default = default\n        self.option_type = option_type\n"
           "        self.option_type.warnings = self.warnings\n\n\n"
           "class ListOfItems(Generic[T], _ItemsOption[List[T]]):"),
          (OPTIONS, "class DictOfItems(Generic[T], BaseConfigOption[Dict[str, T]]):",
           "class DictOfItems(Generic[T], _ItemsOption[Dict[str, T]]):"),
          (OPTIONS, ITEMS_INIT + "    def __repr__(self) -> str:\n        return f'", "    def __repr__(self) -> str:\n        return f'"),
          (OPTIONS, ITEMS_INIT + "    def __repr__(self) -> str:\n        return f\"", "    def __repr__(self) -> str:\n        return f\"")),
         ITEMS_WITNESS),
    Case("M7", "mkdocs", ITEMS, BROKEN, "borrow __init__ from a class that is not a parent",
         ((OPTIONS, ITEMS_INIT + "    def __repr__(self) -> str:\n        return f\"",
           "    __init__ = ListOfItems.__init__\n\n    def __repr__(self) -> str:\n        return f\""),),
         ITEMS_WITNESS),
    Case("M8", "mkdocs", "_filter_paths", GOOD, "remove a private function that nothing calls",
         (("mkdocs/structure/files.py", "\n\ndef _filter_paths(", "", ""),
          ),
         "from mkdocs.structure import files\nprint(files._sort_files(['b.md', 'index.md', 'a.md']))"),
]  # fmt: skip
