"""Find functions that do the same thing, and show exactly where near-copies differ.

Two functions are copies when they are identical after renaming local variables and
dropping docstrings and type hints. Names from outside the function are compared by what
they are bound to in each file, because the same name can mean two different things.
"""

from __future__ import annotations

import ast
import builtins
import copy
import difflib
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property

from architect.features.scan.domain.models import Finding, Kind, Location, Verdict

Function = ast.FunctionDef | ast.AsyncFunctionDef
MIN_STATEMENTS = 4
MIN_SIMILARITY = 0.8
MIN_SHARED_METHODS = 3
_MAX_DIFF_LINES = 24


@dataclass(frozen=True, eq=False)
class Candidate:
    """A function big enough to be worth merging."""

    path: str
    symbol: str
    node: Function
    bindings: dict[str, str]
    """What each module-level name in this file refers to."""
    owner: ast.ClassDef | None
    in_function: bool

    @property
    def location(self) -> Location:
        return Location(self.path, self.node.lineno, self.node.end_lineno or self.node.lineno)

    @cached_property
    def renamed(self) -> Function:
        return normalise(self.node)

    @cached_property
    def fingerprint(self) -> str:
        return ast.dump(self.renamed)

    @cached_property
    def shape(self) -> list[str]:
        """One line per statement, with every local name hidden."""
        return ast.unparse(normalise(self.node, numbered=False)).splitlines()

    @cached_property
    def size(self) -> int:
        return sum(isinstance(n, ast.stmt) for n in ast.walk(self.renamed)) - 1

    @cached_property
    def outside_names(self) -> dict[str, str]:
        local = _local_names(self.node)
        used = {n.id for n in ast.walk(self.renamed) if isinstance(n, ast.Name)}
        return {
            name: self.bindings.get(name, "unknown")
            for name in used - local
            if not name.startswith("$") and (name in self.bindings or not hasattr(builtins, name))
        }


def find_clones(files: Iterable[tuple[str, ast.Module]]) -> list[Finding]:
    everything = [c for path, tree in files for c in collect(path, tree)]
    candidates = [c for c in everything if c.size >= MIN_STATEMENTS]
    groups: dict[str, list[Candidate]] = defaultdict(list)
    for candidate in candidates:
        groups[candidate.fingerprint].append(candidate)
    copies = [group for group in groups.values() if len(group) > 1]
    representatives = [group[0] for group in groups.values()]
    pairs = list(_near_pairs(representatives))

    families = _copied_classes(copies)
    copies = [g for g in copies if _owner_key(g) not in families]
    pairs = [p for p in pairs if _owner_key(p[:2]) not in families]
    return [
        *(_class_finding(members, everything) for members in families.values()),
        *(_exact_finding(group) for group in copies),
        *(_near_finding(a, b, score) for a, b, score in pairs),
    ]


def collect(path: str, tree: ast.Module) -> Iterator[Candidate]:
    bindings = _module_bindings(path, tree)

    def visit(node: ast.AST, owners: tuple[ast.AST, ...]) -> Iterator[Candidate]:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, Function):
                names = [o.name for o in owners if isinstance(o, Function | ast.ClassDef)]
                scope = owners[-1] if owners else None
                yield Candidate(
                    path=path,
                    symbol=".".join([*names, child.name]),
                    node=child,
                    bindings=bindings,
                    owner=scope if isinstance(scope, ast.ClassDef) else None,
                    in_function=any(isinstance(o, Function) for o in owners),
                )
            is_scope = isinstance(child, Function | ast.ClassDef)
            yield from visit(child, (*owners, child) if is_scope else owners)

    yield from visit(tree, ())


def normalise(node: Function, *, numbered: bool = True) -> Function:
    """Copy a function with its local names, docstrings and type hints neutralised."""
    clean = copy.deepcopy(node)
    clean.decorator_list = []
    return _Renamer(_local_names(node), node.name, numbered).visit(clean)


class _Renamer(ast.NodeTransformer):
    def __init__(self, local: set[str], own_name: str, numbered: bool) -> None:
        self._local = local | {own_name}
        self._numbered = numbered
        self._seen: dict[str, str] = {}

    def _new(self, name: str) -> str:
        if name not in self._local:
            return name
        return self._seen.setdefault(name, f"${len(self._seen)}" if self._numbered else "$")

    def visit_FunctionDef(self, node: Function) -> ast.AST:
        node.name = self._new(node.name)
        node.returns = None
        node.type_params = []
        node.body = _without_docstring(node.body)
        return self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_arg(self, node: ast.arg) -> ast.AST:
        return ast.arg(arg=self._new(node.arg))

    def visit_Name(self, node: ast.Name) -> ast.AST:
        node.id = self._new(node.id)
        return node

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.AST:
        node.name = self._new(node.name) if node.name else None
        return self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AST:
        if node.value is None:
            return ast.copy_location(ast.Pass(), node)
        plain = ast.Assign(targets=[node.target], value=node.value)
        return self.generic_visit(ast.copy_location(plain, node))


def _local_names(node: Function) -> set[str]:
    names: set[str] = set()
    shared: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store | ast.Del):
            names.add(child.id)
        elif isinstance(child, ast.arg):
            names.add(child.arg)
        elif (
            isinstance(child, ast.ExceptHandler)
            and child.name
            or isinstance(child, Function)
            and child is not node
        ):
            names.add(child.name)
        elif isinstance(child, ast.Global | ast.Nonlocal):
            shared.update(child.names)
    return names - shared


def _without_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    match body:
        case [ast.Expr(value=ast.Constant(value=str())), *rest]:
            return rest or [ast.copy_location(ast.Pass(), body[0])]
    return body


def _module_bindings(path: str, tree: ast.Module) -> dict[str, str]:
    found: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                found[name] = f"import {alias.name if alias.asname else name}"
        elif isinstance(node, ast.ImportFrom):
            source = _import_source(path, node)
            for alias in node.names:
                found[alias.asname or alias.name] = f"{source}.{alias.name}"
        elif isinstance(node, Function | ast.ClassDef):
            found[node.name] = f"defined in {path}"
        else:
            for child in ast.walk(node):
                if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
                    found[child.id] = f"defined in {path}"
    return found


def _import_source(path: str, node: ast.ImportFrom) -> str:
    """Spell out relative imports, because `.util` means another file in another folder."""
    if not node.level:
        return node.module or ""
    folder = path.split("/")[: -node.level]
    return ".".join([*folder, *([node.module] if node.module else [])])


def _owner_key(group: Iterable[Candidate]) -> tuple[int, ...] | None:
    owners = {id(c.owner) for c in group}
    return tuple(sorted(owners)) if len(owners) > 1 and id(None) not in owners else None


def _copied_classes(copies: list[list[Candidate]]) -> dict[tuple[int, ...], list[Candidate]]:
    """Classes that share several identical methods are one problem, not one per method."""
    shared: dict[tuple[int, ...], list[list[Candidate]]] = defaultdict(list)
    for group in copies:
        if key := _owner_key(group):
            shared[key].append(group)
    return {
        key: list({id(c.owner): c for g in groups for c in g}.values())
        for key, groups in shared.items()
        if len(groups) >= MIN_SHARED_METHODS
    }


def _class_finding(members: list[Candidate], everything: list[Candidate]) -> Finding:
    methods = [{c.node.name: c for c in everything if c.owner is m.owner} for m in members]
    common = sorted(set.intersection(*(set(m) for m in methods)))
    same = [n for n in common if len({m[n].fingerprint for m in methods}) == 1]
    differ = [n for n in common if n not in same]
    only_some = sorted(set().union(*methods) - set(common))
    doubts = []
    if differ:
        doubts.append(f"methods with the same name but different code: {', '.join(differ)}")
    if only_some:
        doubts.append(f"methods that not every copy has: {', '.join(only_some)}")
    details = [_difference(methods[0][n], methods[1][n])[0] for n in differ[:3]]
    return Finding(
        kind=Kind.DUPLICATE,
        verdict=Verdict.REVIEW if doubts else Verdict.CANDIDATE,
        title="same class written more than once",
        symbol=" = ".join(sorted({m.owner.name for m in members if m.owner})),
        locations=tuple(
            sorted(
                Location(m.path, m.owner.lineno, m.owner.end_lineno or m.owner.lineno)
                for m in members
                if m.owner
            )
        ),
        proofs=(f"{len(same)} methods are identical after renaming local variables",),
        doubts=tuple(doubts),
        detail="\n".join(details),
    )


def _exact_finding(group: list[Candidate]) -> Finding:
    doubts = _merge_doubts(group)
    return Finding(
        kind=Kind.DUPLICATE,
        verdict=Verdict.REVIEW if doubts else Verdict.CANDIDATE,
        title="same function written more than once",
        symbol=" = ".join(sorted({c.symbol for c in group})),
        locations=tuple(sorted(c.location for c in group)),
        proofs=("identical after renaming local variables",),
        doubts=tuple(doubts),
    )


def _merge_doubts(group: list[Candidate]) -> list[str]:
    doubts = []
    first = group[0]
    for name in sorted(set().union(*(c.outside_names for c in group))):
        if len({c.outside_names[name] for c in group if name in c.outside_names}) > 1:
            doubts.append(f"`{name}` refers to different things in each file")
    if len({id(c.owner) for c in group}) > 1 and any(c.owner for c in group):
        doubts.append("belongs to different classes, so merging needs a shared base or helper")
    if any(c.in_function for c in group):
        doubts.append("nested in another function and may use its variables")
    decorators = {tuple(ast.dump(d) for d in c.node.decorator_list) for c in group}
    if len(decorators) > 1:
        doubts.append("decorators differ")
    if any(type(c.node) is not type(first.node) for c in group):
        doubts.append("one is async and one is not")
    return doubts


def _near_pairs(items: list[Candidate]) -> Iterator[tuple[Candidate, Candidate, float]]:
    ordered = sorted(items, key=lambda c: len(c.shape))
    for index, a in enumerate(ordered):
        limit = len(a.shape) * (2 / MIN_SIMILARITY - 1)
        for b in ordered[index + 1 :]:
            if len(b.shape) > limit:
                break
            if a.path == b.path and _overlaps(a.location, b.location):
                continue
            matcher = difflib.SequenceMatcher(None, a.shape, b.shape, autojunk=False)
            if matcher.quick_ratio() >= MIN_SIMILARITY and matcher.ratio() >= MIN_SIMILARITY:
                yield a, b, matcher.ratio()


def _near_finding(a: Candidate, b: Candidate, score: float) -> Finding:
    if b.location < a.location:
        a, b = b, a
    detail, changed = _difference(a, b)
    return Finding(
        kind=Kind.DUPLICATE,
        verdict=Verdict.REVIEW,
        title="almost the same function",
        symbol=f"{a.symbol} ~ {b.symbol}",
        locations=(a.location, b.location),
        proofs=(f"{score:.0%} of the statements match",),
        doubts=(
            f"{changed} lines differ, and the difference may be deliberate",
            *_merge_doubts([a, b]),
        ),
        detail=detail,
    )


def _difference(a: Candidate, b: Candidate) -> tuple[str, int]:
    left, right = (ast.unparse(_plain(c.node)).splitlines() for c in (a, b))
    diff = list(difflib.unified_diff(left, right, lineterm="", n=1))[2:]
    changed = sum(line[0] in "+-" for line in diff)
    if len(diff) > _MAX_DIFF_LINES:
        rest = len(diff) - _MAX_DIFF_LINES
        diff = [*diff[:_MAX_DIFF_LINES], f"... {rest} more lines"]
    return "\n".join(diff), changed


def _plain(node: Function) -> Function:
    clean = copy.deepcopy(node)
    clean.body = _without_docstring(clean.body)
    return clean


def _overlaps(a: Location, b: Location) -> bool:
    return a.line <= b.end_line and b.line <= a.end_line
