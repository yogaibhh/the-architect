"""Invent inputs for a function from its type hints and from calls seen during the tests."""

from __future__ import annotations

import ast
import string
from collections.abc import Iterable

from hypothesis import HealthCheck, Phase, given, settings
from hypothesis import strategies as st

Shape = list
_SIMPLE = {"int", "float", "str", "bytes", "bool"}
_LISTS = {"list", "List", "Sequence", "Iterable", "Collection", "MutableSequence"}
_SETS = {"set", "Set", "AbstractSet", "MutableSet"}
_DICTS = {"dict", "Dict", "Mapping", "MutableMapping"}
_TEXT = (
    string.ascii_letters + string.digits + " _-.,:;/\\'\"()[]{}<>=+*&%$#@!?\n\t" + "\u00e9\u4e2d"
)


class Unknown(ValueError):
    """There is no safe way to invent this value."""


def make_inputs(node: ast.FunctionDef, calls: list[list[Shape]], count: int) -> list[str]:
    """Return `count` different argument lists as Python literals. Raise Unknown if impossible."""
    strategy = _arguments(node, calls)
    found: dict[str, None] = {}

    @settings(
        max_examples=count * 2,
        phases=[Phase.generate],
        derandomize=True,
        database=None,
        deadline=None,
        suppress_health_check=list(HealthCheck),
    )
    @given(strategy)
    def collect(value) -> None:
        found[repr(value)] = None

    collect()
    return list(found)[:count]


def _arguments(node: ast.FunctionDef, calls: list[list[Shape]]) -> st.SearchStrategy:
    args = node.args
    positional = [*args.posonlyargs, *args.args]
    named = [*positional, *args.kwonlyargs]
    seen = {arg.arg: [c[i] for c in calls if i < len(c)] for i, arg in enumerate(named)}
    first_optional = len(positional) - len(args.defaults)

    values, known = [], len(positional)
    for index, arg in enumerate(positional):
        try:
            values.append(_value(arg, seen[arg.arg]))
        except Unknown:
            if index < first_optional:
                raise
            known = index  # Leave this optional parameter and the ones after it at their default.
            break
    keywords = {}
    for arg, default in zip(args.kwonlyargs, args.kw_defaults, strict=True):
        try:
            value = _value(arg, seen[arg.arg])
        except Unknown:
            if default is None:
                raise
            continue
        keywords[arg.arg] = (value, default is not None)

    lengths = st.integers(min(first_optional, known), known)
    return st.tuples(
        lengths.flatmap(lambda n: st.tuples(*values[:n])),
        st.fixed_dictionaries(
            {name: value for name, (value, optional) in keywords.items() if not optional},
            optional={name: value for name, (value, optional) in keywords.items() if optional},
        ),
    )


def _value(arg: ast.arg, seen: list[Shape]) -> st.SearchStrategy:
    shapes = [*_from_hint(arg.annotation), *seen]
    if not shapes:
        raise Unknown(f"nothing is known about parameter `{arg.arg}`")
    return from_shapes(shapes)


def from_shapes(shapes: Iterable[Shape]) -> st.SearchStrategy:
    groups: dict[str, list[Shape]] = {}
    for shape in shapes:
        groups.setdefault(shape[0], []).append(shape)
    if "object" in groups:
        raise Unknown(f"it takes a {groups['object'][0][1]} object")
    return st.one_of([_of_kind(kind, group) for kind, group in groups.items()])


def _of_kind(kind: str, group: list[Shape]) -> st.SearchStrategy:
    if kind == "NoneType":
        return st.none()
    if kind == "bool":
        return st.booleans()
    if kind in _SIMPLE:
        return _simple(kind, [s[1] for s in group if len(s) > 1])
    if kind == "dict":
        return _dictionary([pair for s in group for pair in s[1]])
    inner = [item for s in group for item in s[1]]
    if kind == "tuple" and len({len(s[1]) for s in group}) == 1 and inner:
        return st.tuples(
            *(from_shapes(column) for column in zip(*(s[1] for s in group), strict=True))
        )
    items = from_shapes(inner) if inner else st.integers(-10, 10)
    if kind in {"set", "frozenset"}:
        return st.sets(items, max_size=6)
    lists = st.lists(items, max_size=8)
    return lists.map(tuple) if kind == "tuple" else lists


def _simple(kind: str, examples: list) -> st.SearchStrategy:
    fresh = {
        "int": st.integers(-5, 5) | st.integers(-1000, 1000),
        "float": st.floats(-1e6, 1e6, allow_nan=False).map(lambda x: round(x, 6)),
        "str": st.text(_TEXT, max_size=12),
        "bytes": st.binary(max_size=12),
    }[kind]
    if not examples:
        return fresh
    known = st.sampled_from(list(dict.fromkeys(examples)))
    if kind == "str":
        return known | st.tuples(known, st.text(_TEXT, max_size=3)).map("".join) | fresh
    return known | fresh


def _dictionary(pairs: list[list[Shape]]) -> st.SearchStrategy:
    if not pairs:
        return st.dictionaries(st.text(_TEXT, max_size=5), st.integers(-10, 10), max_size=5)
    keys = [key for key, _ in pairs]
    if all(key[0] == "str" and len(key) > 1 for key in keys):
        by_key: dict[str, list[Shape]] = {}
        for key, value in pairs:
            by_key.setdefault(key[1], []).append(value)
        return st.fixed_dictionaries({}, optional={k: from_shapes(v) for k, v in by_key.items()})
    return st.dictionaries(from_shapes(keys), from_shapes([v for _, v in pairs]), max_size=6)


def _from_hint(hint: ast.expr | None) -> list[Shape]:
    """Translate a type hint. An empty list means the hint says nothing useful."""
    if isinstance(hint, ast.Constant):
        if hint.value is None:
            return [["NoneType"]]
        return _from_quoted(hint.value)
    if isinstance(hint, ast.BinOp) and isinstance(hint.op, ast.BitOr):
        return _all_or_nothing([hint.left, hint.right])
    name = _name(hint.value if isinstance(hint, ast.Subscript) else hint)
    if not isinstance(hint, ast.Subscript):
        if name in _SIMPLE:
            return [[name]]
        return _container(name, [])
    inner = list(hint.slice.elts) if isinstance(hint.slice, ast.Tuple) else [hint.slice]
    if name == "Optional":
        return [["NoneType"], *found] if (found := _from_hint(inner[0])) else []
    if name == "Union":
        return _all_or_nothing(inner)
    if name == "Literal":
        values = [i.value for i in inner if isinstance(i, ast.Constant)]
        return [[type(v).__name__, v] for v in values if type(v) in (int, str)]
    return _container(name, inner)


def _container(name: str | None, inner: list[ast.expr]) -> list[Shape]:
    if name in {"tuple", "Tuple"}:
        if len(inner) == 2 and isinstance(inner[1], ast.Constant) and inner[1].value is Ellipsis:
            found = _from_hint(inner[0])
            return [["tuple", found], ["tuple", found * 2]] if found else []
        parts = [_from_hint(i) for i in inner]
        return [["tuple", [p[0] for p in parts]]] if parts and all(parts) else []
    kind = "list" if name in _LISTS else "set" if name in _SETS else None
    if kind and inner:
        found = _from_hint(inner[0])
        return [[kind, found]] if found else []
    if name in _DICTS and len(inner) == 2:
        keys, values = _from_hint(inner[0]), _from_hint(inner[1])
        return [["dict", [[k, v] for k in keys for v in values]]] if keys and values else []
    return []


def _all_or_nothing(hints: list[ast.expr]) -> list[Shape]:
    parts = [_from_hint(h) for h in hints]
    return [shape for part in parts for shape in part] if all(parts) else []


def _from_quoted(value: object) -> list[Shape]:
    try:
        return _from_hint(ast.parse(str(value), mode="eval").body)
    except SyntaxError:
        return []


def _name(node: ast.expr | None) -> str | None:
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", None)
