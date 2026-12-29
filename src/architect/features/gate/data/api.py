"""G4: can code outside this repo still use everything it used before?"""

from __future__ import annotations

import logging
from pathlib import Path

import griffe

from architect.core.verdict import CheckResult, Outcome
from architect.features.gate.data.sandbox import import_roots, module_name
from architect.features.gate.domain.models import Change
from architect.features.gate.domain.names import lost_names

CODE, NAME = "G4", "Public names"


def check_api(change: Change, before: Path, after: Path) -> CheckResult:
    problems = lost_names(change)
    if not change.is_app:
        packages = {module_name(p).split(".")[0] for p in change.touched if p in change.old.trees}
        for package in sorted(packages):
            problems += _breaking_changes(package, before, after)
    if problems:
        return CheckResult(CODE, NAME, Outcome.REJECTED, tuple(dict.fromkeys(problems)))
    note = "no other name disappeared"
    note += ", public names were not compared (--app)" if change.is_app else " and signatures match"
    return CheckResult(CODE, NAME, Outcome.PASSED, (note,))


def _breaking_changes(package: str, before: Path, after: Path) -> list[str]:
    logging.getLogger("griffe").setLevel(logging.CRITICAL)
    old, new = (_load(package, root) for root in (before, after))
    return [
        f"{change.kind.value.lower()}: `{change.obj.path}`"
        for change in griffe.find_breaking_changes(old, new)
    ]


def _load(package: str, root: Path) -> griffe.Object | griffe.Alias:
    """Read a package from its files only, never by importing it."""
    return griffe.load(
        package,
        search_paths=[str(p) for p in import_roots(root)],
        allow_inspection=False,
        resolve_aliases=True,
        resolve_external=False,
    )
