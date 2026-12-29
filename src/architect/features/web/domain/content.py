"""W4: is everything that was on the page still there, for eyes and for screen readers?"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence

from architect.core.verdict import CheckResult, Outcome
from architect.features.web.domain.audits import NAMING
from architect.features.web.domain.models import PageView

CODE, NAME = "W4", "Page content"
_NAMELESS = re.compile(r"[a-z]+(?: \[[^\]]*\])*")


def check_content(
    audit: str, before: Sequence[tuple[PageView, ...]], after: tuple[PageView, ...]
) -> CheckResult:
    lost: dict[str, list[str]] = {}
    gained: dict[str, list[str]] = {}
    for index, new in enumerate(after):
        old = [views[index] for views in before]
        for what in _lost_items(old, new) + _lost_entries(audit, old, new):
            lost.setdefault(what, []).append(new.name)
        for what in _new_items(old, new):
            gained.setdefault(what, []).append(new.name)
    if lost:
        return _result(Outcome.REJECTED, *_describe(lost, "is gone", len(after)))
    if gained:
        return _result(Outcome.NEEDS_DECISION, *_describe(gained, "is new", len(after)))
    seen = max(len(view.items) for view in after)
    return _result(
        Outcome.PASSED, f"all {seen} visible parts are still there in {len(after)} views"
    )


def _lost_items(old: Sequence[PageView], new: PageView) -> list[str]:
    gone = _always(Counter(i.key for i in v.items) for v in old) - Counter(i.key for i in new.items)
    labels = {i.key: f"{i.kind} `{i.label}`" for i in old[0].items}
    return [labels[key] for key in gone]


def _new_items(old: Sequence[PageView], new: PageView) -> list[str]:
    known = [{i.key for i in view.items} for view in old]
    changes = set.union(*known) != set.intersection(*known)
    return [] if changes else [f"{i.kind} `{i.label}`" for i in new.items if i.key not in known[0]]


def _lost_entries(audit: str, old: Sequence[PageView], new: PageView) -> list[str]:
    """Compare what a screen reader finds."""
    now = Counter(new.tree)
    gone = _always(Counter(view.tree) for view in old) - now
    roles = Counter(_role(entry) for entry in new.tree)
    before = Counter(_role(entry) for entry in old[0].tree)
    lost = []
    for entry in gone:
        if audit in NAMING and _NAMELESS.fullmatch(entry):
            # A fix for a missing name has to change the entry that had none. A picture without
            # a description may also turn into decoration, which screen readers skip.
            role = _role(entry)
            if role == "img" or roles[role] >= before[role]:
                continue
        lost.append(f"`{entry[:80]}` for screen readers")
    return lost


def _always(counts: Iterable[Counter[str]]) -> Counter[str]:
    """What every reading of the unchanged page has. Clocks and random texts drop out."""
    first, *others = counts
    for other in others:
        first &= other
    return first


def _role(entry: str) -> str:
    return entry.partition(" ")[0].partition(":")[0]


def _describe(found: dict[str, list[str]], what: str, views: int) -> list[str]:
    reasons = []
    for name, places in list(found.items())[:3]:
        where = "in every view" if len(places) == views else f"at {', '.join(places)}"
        reasons.append(f"{name} {what} {where}")
    return reasons + ([f"and {len(found) - 3} more"] if len(found) > 3 else [])


def _result(outcome: Outcome, *reasons: str) -> CheckResult:
    return CheckResult(CODE, NAME, outcome, reasons)
