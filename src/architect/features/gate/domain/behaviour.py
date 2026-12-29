"""G5: which functions to compare, and what counts as a difference."""

from __future__ import annotations

import ast
from dataclasses import dataclass

from architect.features.gate.domain.models import Change
from architect.features.gate.domain.structure import Function, Names, changed_functions, names_of
from architect.features.scan.domain.models import Kind

INPUTS = 200
MIN_USEFUL = 20
MAX_EXTRA = 40
_BAD_INPUT = {"raised TypeError", "raised AttributeError"}


@dataclass(frozen=True)
class Target:
    """One function and where to find it on each side of the change."""

    path: str
    name: str
    node: ast.FunctionDef
    new_path: str
    new_name: str
    is_required: bool
    """True if the change touched this function, so skipping it leaves a gap."""

    @property
    def key(self) -> str:
        return f"{self.path}::{self.name}"


@dataclass(frozen=True)
class Comparison:
    useful: int
    difference: str | None


def choose_targets(change: Change) -> tuple[list[Target], dict[str, str]]:
    """Return functions to compare, and touched functions that cannot be called with a reason."""
    targets: list[Target] = []
    skipped: dict[str, str] = {}
    merged = _merged(change)
    for path in change.touched:
        old_tree, new_tree = change.old.trees.get(path), change.new.trees.get(path)
        if old_tree is None:
            continue
        old, new = names_of(old_tree), names_of(new_tree)
        required = {name for p, name in merged if p == path}
        if new_tree is not None:
            required |= changed_functions(old_tree, new_tree)
        for name, node in old.definitions.items():
            is_required = name in required
            if not isinstance(node, Function):
                continue
            if problem := _cannot_call(name, node, old):
                if is_required:
                    skipped[name] = problem
                continue
            place = _new_place(change, path, name, new, merged)
            if place:
                targets.append(Target(path, name, node, *place, is_required))
    extra = [t for t in targets if not t.is_required][:MAX_EXTRA]
    return [t for t in targets if t.is_required] + extra, skipped


def compare(first: list[str], again: list[str], new: list[str], inputs: list[str]) -> Comparison:
    """Compare results per input. `first` and `again` both come from the old code."""
    useful = 0
    for text, a, b, c in zip(inputs, first, again, new, strict=True):
        if a != b or a.startswith("returned OPAQUE"):
            continue  # The old code does not repeat itself here, so it proves nothing.
        useful += a.startswith("returned")
        if a != c and not (a in _BAD_INPUT and c in _BAD_INPUT):
            args, kwargs = ast.literal_eval(text)
            shown = ", ".join([*map(repr, args), *(f"{k}={v!r}" for k, v in kwargs.items())])
            return Comparison(useful, f"({shown[:200]}): {a[:200]} before, {c[:200]} now")
    return Comparison(useful, None)


def _merged(change: Change) -> list[tuple[str, str]]:
    """Functions named by a duplicate finding, as (path, name)."""
    if change.finding.kind is not Kind.DUPLICATE:
        return []
    found = []
    for path in {p.path for p in change.finding.locations}:
        for name, node in names_of(change.old.trees.get(path)).definitions.items():
            here = [p for p in change.finding.locations if p.path == path]
            if isinstance(node, Function) and any(
                p.line <= node.lineno <= p.end_line for p in here
            ):
                found.append((path, name))
    return found


def _cannot_call(name: str, node: Function, names: Names) -> str | None:
    if isinstance(node, ast.AsyncFunctionDef):
        return "it is async"
    owner = name.rpartition(".")[0]
    decorators = {getattr(d, "id", None) for d in node.decorator_list}
    if owner and "staticmethod" not in decorators:
        return f"it is a method of {owner}"
    return None


def _new_place(
    change: Change, path: str, name: str, new: Names, merged: list[tuple[str, str]]
) -> tuple[str, str] | None:
    if path in change.new.trees and new.is_bound(name):
        return path, name
    if (path, name) in merged:
        # This copy is gone. The copy that stayed must do the same.
        for other_path, other_name in merged:
            tree = change.new.trees.get(other_path)
            if other_name in names_of(tree).definitions:
                return other_path, other_name
    return None
