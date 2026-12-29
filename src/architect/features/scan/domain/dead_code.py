"""Decide how sure we are that unreferenced code is really dead.

The first proof is static: no other code mentions the name. The second is the absence
of doubts: decorators, strings, runtime lookups, inheritance, public names and so on.
"""

from __future__ import annotations

import ast
import builtins
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace

from architect.features.scan.domain.models import Finding, Kind, Location, Verdict
from architect.features.scan.domain.usage import UsageIndex, module_stem

Function = ast.FunctionDef | ast.AsyncFunctionDef
Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef

_INERT_DECORATORS = {
    "staticmethod", "classmethod", "property", "cached_property", "lru_cache", "cache",
    "wraps", "contextmanager", "asynccontextmanager", "final", "total_ordering",
}  # fmt: skip
_LABELS = {
    "unreachable_code": "code that can never run",
    "function": "unused function",
    "method": "unused method",
    "class": "unused class",
    "property": "unused property",
    "import": "unused import",
    "variable": "unused variable",
    "attribute": "unused attribute",
    "argument": "unused argument",
}


@dataclass(frozen=True)
class Unreferenced:
    """One name (or block) that static analysis found no use for."""

    path: str
    name: str
    type: str
    line: int
    end_line: int
    confidence: int


@dataclass(frozen=True)
class Context:
    """Where an unreferenced item sits in its file."""

    node: ast.AST | None
    parents: tuple[ast.AST, ...]

    @property
    def owner(self) -> ast.ClassDef | None:
        return next((p for p in reversed(self.parents) if isinstance(p, ast.ClassDef)), None)

    @property
    def scope(self) -> Definition | None:
        """The nearest enclosing function or class. None at module level."""
        return next((p for p in reversed(self.parents) if isinstance(p, Definition)), None)

    @property
    def in_function(self) -> bool:
        return isinstance(self.scope, Function)


class ClassIndex:
    """All classes in the repository, to see what a base class may do with its children."""

    def __init__(self, trees: Iterable[ast.Module]) -> None:
        self._classes: dict[str, list[ast.ClassDef]] = {}
        self._lists_subclasses = False
        for tree in trees:
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    self._classes.setdefault(node.name, []).append(node)
                elif isinstance(node, ast.Attribute) and node.attr == "__subclasses__":
                    self._lists_subclasses = True

    def member_doubt(self, owner: ast.ClassDef, name: str) -> str | None:
        """Could a base class, or the framework behind it, use this member?"""
        for base, known in self._ancestors(owner):
            if known is not None:
                if name in _members(known):
                    return f"overrides {base}.{name}"
            elif not hasattr(builtins, base) or hasattr(getattr(builtins, base), name):
                return f"may be used by its base class {base}, defined elsewhere"
        return None

    def class_doubt(self, node: ast.ClassDef) -> str | None:
        """Could a base class find this class without anyone naming it?"""
        for base, known in self._ancestors(node):
            if known is None and not hasattr(builtins, base):
                return f"its base class {base}, defined elsewhere, may find it by itself"
            if known is not None and (known.keywords or "__init_subclass__" in _members(known)):
                return f"its base class {base} may register it"
        if node.bases and self._lists_subclasses:
            return "this repo lists subclasses at runtime with __subclasses__()"
        return None

    def _ancestors(self, node: ast.ClassDef) -> Iterator[tuple[str, ast.ClassDef | None]]:
        """Every base class by name, with its definition when the repo has exactly one."""
        seen = {"object"}
        queue = [*node.bases, *(k.value for k in node.keywords)]
        while queue:
            base = last_name(queue.pop(0)) or "(computed)"
            if base in seen:
                continue
            seen.add(base)
            known = self._classes.get(base, [])
            yield base, known[0] if len(known) == 1 else None
            if len(known) == 1:
                queue += [*known[0].bases, *(k.value for k in known[0].keywords)]


def judge(
    item: Unreferenced, tree: ast.Module, usage: UsageIndex, classes: ClassIndex, *, is_app: bool
) -> Finding | None:
    """Weigh one item. None means Python itself requires it, so there is nothing to report."""
    context = find_context(tree, item)
    if isinstance(context.node, ast.arg):
        item = replace(item, type="argument")  # vulture calls some parameters variables
        if context.in_function and _is_dunder(context.scope.name):
            return None
    if isinstance(context.node, Function) and context.owner is None and _is_dunder(item.name):
        return None  # Python calls module-level hooks such as __getattr__ by itself.
    if item.type == "unreachable_code":
        proofs = ["control flow never reaches these lines"]
        doubts = list(_unreachable_doubts(tree, item))
    else:
        proofs = [f"no Python code refers to `{item.name}` (vulture, {item.confidence}%)"]
        doubts = [
            *_syntax_doubts(item, context),
            *_reach_doubts(item, context, classes, is_app=is_app),
        ]
        if not _is_plain_local(item, context):
            is_import = item.type == "import"
            doubts += usage.doubts_for(item.name, module_stem(item.path), is_import=is_import)
        if not doubts:
            proofs.append("no string, decorator, runtime lookup, config or doc points to it")
    return Finding(
        kind=Kind.DEAD_CODE,
        verdict=Verdict.REVIEW if doubts else Verdict.CANDIDATE,
        title=_LABELS.get(item.type, item.type),
        symbol=_qualified(item, context),
        locations=(Location(item.path, item.line, item.end_line),),
        proofs=tuple(proofs),
        doubts=tuple(dict.fromkeys(doubts)),
    )


def find_context(tree: ast.Module, item: Unreferenced) -> Context:
    best = Context(None, ())
    for node, parents in _walk_with_parents(tree):
        if _defines(node, item) and item.line <= node.lineno <= item.end_line:
            best = Context(node, parents)
            break
    return best


def last_name(node: ast.AST | None) -> str | None:
    """`functools.lru_cache(maxsize=1)` -> `lru_cache`."""
    while isinstance(node, ast.Call | ast.Subscript):
        node = node.func if isinstance(node, ast.Call) else node.value
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", None)


def _syntax_doubts(item: Unreferenced, context: Context) -> Iterator[str]:
    node = context.node
    if node is None:
        yield "its definition could not be located exactly"
    if item.type == "argument":
        yield "removing a parameter changes how the function is called"
    if isinstance(node, Definition):
        for decorator in node.decorator_list:
            name = last_name(decorator)
            if name not in _INERT_DECORATORS:
                yield f"decorator @{name} may register it somewhere"
    if isinstance(node, ast.Attribute) and last_name(node.value) not in {"self", "cls"}:
        yield "set on an object that is not `self`, whose class may read it"
    if item.type == "import":
        yield from _import_doubts(item, context)
    if item.type == "variable" and isinstance(node, ast.Name):
        yield from _variable_doubts(context)


def _import_doubts(item: Unreferenced, context: Context) -> Iterator[str]:
    node = context.node
    if any(isinstance(p, ast.Try | ast.TryStar) for p in context.parents):
        yield "imported inside try, possibly to test that it exists"
    if isinstance(node, ast.Import | ast.ImportFrom):
        if any(alias.asname == alias.name == item.name for alias in node.names):
            yield "`import x as x` marks a deliberate re-export"
        if not _is_stdlib(node):
            yield "importing this module may have side effects"


def _variable_doubts(context: Context) -> Iterator[str]:
    parent = context.parents[-1] if context.parents else None
    if isinstance(parent, ast.Tuple | ast.List | ast.Starred):
        yield "part of an unpacking, so it cannot be removed on its own"
    elif isinstance(parent, ast.For | ast.AsyncFor | ast.comprehension | ast.withitem):
        yield "bound by a loop or with statement"
    value = getattr(parent, "value", None)
    if value is not None and any(isinstance(n, ast.Call | ast.Await) for n in ast.walk(value)):
        yield "the assigned expression is a call that may have side effects"


def _reach_doubts(
    item: Unreferenced, context: Context, classes: ClassIndex, *, is_app: bool
) -> Iterator[str]:
    if isinstance(context.node, ast.ClassDef) and (doubt := classes.class_doubt(context.node)):
        yield doubt
    owner = context.owner
    is_member = isinstance(context.scope, ast.ClassDef)
    if owner is not None and (is_member or item.type == "attribute"):
        if doubt := classes.member_doubt(owner, item.name):
            yield doubt
        if item.type == "variable" and owner.decorator_list:
            yield f"field of a class changed by @{last_name(owner.decorator_list[0])}"
    if not is_app and item.type not in {"import", "argument"} and _is_public(item, context):
        yield "public name, so code outside this repo may use it"


def _is_public(item: Unreferenced, context: Context) -> bool:
    if context.in_function and item.type != "attribute":
        return False
    owners = [p.name for p in context.parents if isinstance(p, ast.ClassDef)]
    modules = [p for p in item.path.removesuffix(".py").split("/") if p != "__init__"]
    names = [*modules, *owners, item.name]
    return not any(n.startswith("_") and not n.startswith("__") for n in names)


def _is_plain_local(item: Unreferenced, context: Context) -> bool:
    """A local variable cannot be reached by name from anywhere else."""
    return item.type in {"variable", "argument"} and context.in_function


def _unreachable_doubts(tree: ast.Module, item: Unreferenced) -> Iterator[str]:
    for node in ast.walk(tree):
        is_yield = isinstance(node, ast.Yield | ast.YieldFrom)
        if is_yield and item.line <= node.lineno <= item.end_line:
            yield "contains `yield`, which makes the whole function a generator even if never run"
            return


def _is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def _is_stdlib(node: ast.Import | ast.ImportFrom) -> bool:
    if isinstance(node, ast.ImportFrom):
        names = [node.module or ""] if not node.level else [""]
    else:
        names = [alias.name for alias in node.names]
    return all(name.split(".")[0] in sys.stdlib_module_names for name in names)


def _defines(node: ast.AST, item: Unreferenced) -> bool:
    match node:
        case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
            return node.name == item.name and item.type in {
                "function",
                "method",
                "class",
                "property",
            }
        case ast.Import() | ast.ImportFrom():
            bound = {(a.asname or a.name).split(".")[0] for a in node.names}
            bound |= {a.asname or a.name for a in node.names}
            return item.type == "import" and item.name in bound
        case ast.Name(ctx=ast.Store()):
            return node.id == item.name and item.type == "variable"
        case ast.Attribute(ctx=ast.Store()):
            return node.attr == item.name and item.type == "attribute"
        case ast.arg():
            return node.arg == item.name and item.type in {"argument", "variable"}
        case ast.ExceptHandler():
            return node.name == item.name and item.type == "variable"
    return False


def _members(cls: ast.ClassDef) -> set[str]:
    names = {n.name for n in cls.body if isinstance(n, Definition)}
    for node in ast.walk(cls):
        if isinstance(node, ast.Name | ast.Attribute) and isinstance(node.ctx, ast.Store):
            names.add(node.id if isinstance(node, ast.Name) else node.attr)
    return names


def _qualified(item: Unreferenced, context: Context) -> str:
    if item.type == "unreachable_code":
        return item.name
    owners = [p.name for p in context.parents if isinstance(p, Definition)]
    return ".".join([*owners, item.name])


def _walk_with_parents(tree: ast.Module) -> Iterator[tuple[ast.AST, tuple[ast.AST, ...]]]:
    stack: list[tuple[ast.AST, tuple[ast.AST, ...]]] = [(tree, ())]
    while stack:
        node, parents = stack.pop()
        if not isinstance(node, ast.Module):
            yield node, parents
        children = (*parents, node) if not isinstance(node, ast.Module) else parents
        stack.extend((child, children) for child in reversed(list(ast.iter_child_nodes(node))))
