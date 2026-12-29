"""Compare two versions of a file by structure instead of text."""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from architect.features.scan.domain.models import Location

Function = ast.FunctionDef | ast.AsyncFunctionDef
Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
Import = ast.Import | ast.ImportFrom
_BLOCKS = ("body", "orelse", "finalbody")


@dataclass
class Names:
    """What a file defines at module and class level."""

    definitions: dict[str, Definition] = field(default_factory=dict)
    """Qualified name -> function, method or class."""
    values: dict[str, str] = field(default_factory=dict)
    """Qualified name -> the constant or expression assigned to it."""
    imports: dict[str, str] = field(default_factory=dict)
    """Name -> where it is imported from."""

    def is_bound(self, qualname: str) -> bool:
        """True if the name still leads somewhere, possibly through an import or alias."""
        parts = qualname.split(".")
        prefixes = {".".join(parts[: n + 1]) for n in range(len(parts))}
        aliased = any(p in self.imports or p in self.values for p in prefixes)
        return qualname in self.definitions or aliased


def names_of(tree: ast.Module | None) -> Names:
    names = Names()
    if tree is not None:
        _collect(tree.body, "", names)
    return names


def _collect(body: Iterable[ast.stmt], owner: str, names: Names) -> None:
    for node in body:
        if isinstance(node, Definition):
            names.definitions[owner + node.name] = node
            if isinstance(node, ast.ClassDef):
                _collect(node.body, f"{owner}{node.name}.", names)
        elif isinstance(node, Import):
            names.imports.update({owner + name: source for name, source in imported(node)})
        elif isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = ast.dump(node.value)
            names.values.update({owner + t.id: value for t in targets if isinstance(t, ast.Name)})
        else:
            for block in _blocks(node):
                _collect(block, owner, names)


def imported(node: Import) -> Iterator[tuple[str, str]]:
    """Yield each bound name with its source."""
    if isinstance(node, ast.Import):
        for alias in node.names:
            yield alias.asname or alias.name.split(".")[0], f"import {alias.name}"
    else:
        for alias in node.names:
            source = "." * node.level + (node.module or "")
            yield alias.asname or alias.name, f"from {source} import {alias.name}"


def changed_functions(old: ast.Module, new: ast.Module) -> set[str]:
    """Functions present on both sides whose code differs."""
    before, after = names_of(old).definitions, names_of(new).definitions
    return {
        name
        for name, node in before.items()
        if isinstance(node, Function)
        and isinstance(after.get(name), Function)
        and ast.dump(node) != ast.dump(after[name])
    }


def enclosing_functions(tree: ast.Module, places: Iterable[Location]) -> set[str]:
    """Outermost functions that contain, but are not, one of the places."""
    found = set()
    for name, node in names_of(tree).definitions.items():
        if isinstance(node, Function):
            start, end = span(node)
            if any(start <= p.line and p.end_line <= end and p.line > start for p in places):
                found.add(name)
    return found


def difference_outside(old: ast.Module, new: ast.Module, places: list[Location]) -> tuple[str, ...]:
    """Describe changes that are not part of removing the code at `places`.

    Functions around a place may change. Everything else must stay exactly the same, apart
    from imports, which are judged separately.
    """
    free = enclosing_functions(old, places)
    before = list(_outline(old.body, places, free, ""))
    after = list(_outline(new.body, [], free, ""))
    if before == after:
        return ()
    lost = [label for label, dump in before if (label, dump) not in after]
    extra = [label for label, dump in after if (label, dump) not in before]
    return tuple(dict.fromkeys([*lost, *extra])) or ("the order of the code",)


def is_pure_removal(old: ast.Module, new: ast.Module, places: list[Location]) -> bool:
    """True if the new version is the old one with only the code at `places` taken out."""
    free = enclosing_functions(old, places)
    before = list(_outline(old.body, places, free, "", inside=True))
    return before == list(_outline(new.body, [], free, "", inside=True))


def import_changes(
    old: ast.Module, new: ast.Module, places: list[Location]
) -> tuple[list[str], list[str]]:
    """Return imports that are new or different, and removed imports the places never used."""
    before, after = _all_imports(old), _all_imports(new)
    added = [f"{name} ({source})" for name, source in sorted(after - before)]
    free = enclosing_functions(old, places)
    used = set()
    for node in ast.walk(old):
        inside = isinstance(node, ast.stmt) and _is_target(node, places)
        if inside or (isinstance(node, Function) and node.name in {f.split(".")[-1] for f in free}):
            used |= _mentioned(node)
    unrelated = [
        name for name, _ in sorted(before - after) if name not in used and name in _mentioned(old)
    ]
    return added, unrelated


def span(node: ast.stmt) -> tuple[int, int]:
    """First and last line, decorators included."""
    decorators = getattr(node, "decorator_list", [])
    first = min([node.lineno, *(d.lineno for d in decorators)])
    return first, node.end_lineno or node.lineno


def size_of(tree: ast.Module | None) -> int:
    """Amount of code, not counting comments, layout and docstrings."""
    if tree is None:
        return 0
    count = 0
    for node in ast.walk(tree):
        count += -1 if is_text(node) else not isinstance(node, ast.expr_context | ast.Pass)
    return count


def is_text(node: ast.AST) -> bool:
    """True for a docstring or another constant that stands on its own."""
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)


def _outline(
    body: Iterable[ast.stmt],
    places: list[Location],
    free: set[str],
    owner: str,
    *,
    inside: bool = False,
) -> Iterator[tuple[str, object]]:
    """List (label, structure) for every statement that has to stay the same.

    Functions named in `free` count as one unknown, unless `inside` asks for their statements.
    """
    after_target = False
    for node in body:
        # A string right below a removed name is its description, so it may go too.
        is_target = _is_target(node, places) or (after_target and is_text(node))
        after_target = is_target
        if is_target or isinstance(node, Import | ast.Pass):
            continue
        if isinstance(node, Function):
            name = owner + node.name
            if name not in free:
                yield f"`{name}`", ast.dump(node)
            elif not inside:
                yield f"`{name}`", None
            else:
                yield f"`{name}`", [ast.dump(n) for n in [node.args, *node.decorator_list]]
                yield from _outline(node.body, places, free, f"{name}.", inside=True)
        elif isinstance(node, ast.ClassDef):
            name = owner + node.name
            head = [ast.dump(n) for n in [*node.bases, *node.keywords, *node.decorator_list]]
            yield f"`{name}`", head
            yield from _outline(node.body, places, free, f"{name}.", inside=inside)
        elif blocks := _blocks(node):
            inner = [
                item
                for block in blocks
                for item in _outline(block, places, free, owner, inside=inside)
            ]
            has_call = any(isinstance(n, ast.Call) for n in ast.walk(_head(node)))
            if inner or has_call:
                yield f"the {type(node).__name__.lower()} block", ast.dump(_head(node))
                yield from inner
        else:
            yield f"`{ast.unparse(node)[:60]}`", ast.dump(node)


def _is_target(node: ast.stmt, places: list[Location]) -> bool:
    start, end = span(node)
    if isinstance(node, Definition) or _blocks(node):
        return any(p.line <= start and end <= p.end_line for p in places)
    return any(start <= p.end_line and p.line <= end for p in places)


def _blocks(node: ast.stmt) -> list[list[ast.stmt]]:
    """Nested statement lists of if, for, while, with, try and match."""
    if isinstance(node, Definition):
        return []
    found = [getattr(node, name) for name in _BLOCKS if getattr(node, name, None)]
    found += [handler.body for handler in getattr(node, "handlers", [])]
    found += [case.body for case in getattr(node, "cases", [])]
    return found


def _head(node: ast.stmt) -> ast.Module:
    """The part of a block statement that is not nested code, such as a condition."""
    parts = [getattr(node, name, None) for name in ("test", "iter", "target", "subject")]
    parts += getattr(node, "items", [])
    parts += [h.type for h in getattr(node, "handlers", [])]
    parts += [c.pattern for c in getattr(node, "cases", [])]
    return ast.Module(body=[p for p in parts if p is not None], type_ignores=[])


def _all_imports(tree: ast.Module) -> set[tuple[str, str]]:
    return {pair for n in ast.walk(tree) if isinstance(n, Import) for pair in imported(n)}


def _mentioned(node: ast.AST) -> set[str]:
    """Names used in code or in short strings such as quoted type hints."""
    found = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            found.add(child.id)
        elif isinstance(child, ast.Constant) and isinstance(child.value, str):
            found.update(child.value.replace(".", " ").replace("[", " ").split()[:20])
        elif isinstance(child, Import):
            found.update(name for name, _ in imported(child))
    return found
