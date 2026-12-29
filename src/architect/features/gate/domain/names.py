"""G4, first half: names that disappear or change value without being part of the finding."""

from __future__ import annotations

from architect.features.gate.domain.models import Change
from architect.features.gate.domain.structure import names_of, span


def lost_names(change: Change) -> list[str]:
    problems = []
    for path in change.touched:
        old, new = names_of(change.old.trees.get(path)), names_of(change.new.trees.get(path))
        for name, node in old.definitions.items():
            if not new.is_bound(name) and not _is_planned(change, path, *span(node)):
                problems.append(f"{path} loses `{name}`, which is not part of the finding")
        for name, value in old.values.items():
            if name in new.values and new.values[name] != value:
                problems.append(f"{path} changes the value of `{name}`")
        if path.endswith("__init__.py") and not change.is_app:
            gone = [name for name in old.imports if not new.is_bound(name)]
            problems += [f"{path} no longer offers `{name}`" for name in gone]
    return problems


def _is_planned(change: Change, path: str, start: int, end: int) -> bool:
    places = [p for p in change.finding.locations if p.path == path]
    # Duplicate findings start at the `def` line, after any decorators.
    return any(start <= p.end_line and p.line <= end and end <= p.end_line for p in places)
