"""W4: is everything that was on the page still there, for eyes and for screen readers?"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence

from architect.core.verdict import CheckResult, Outcome
from architect.features.web.domain.audits import NAMING
from architect.features.web.domain.models import PageView
from architect.features.web.domain.reasons import by_view

CODE, NAME = "W4", "Page content"
_UNNAMED = re.compile(r"([a-z]+)  (.*)")
_NAMELESS = re.compile(r"[a-z]+(?: \[[^\]]*\])*")


def check_content(
    audit: str, before: Sequence[tuple[PageView, ...]], after: tuple[PageView, ...]
) -> CheckResult:
    lost: dict[str, list[str]] = {}
    gained: dict[str, list[str]] = {}
    for index, new in enumerate(after):
        old = [views[index] for views in before]
        for what in lost_parts(audit, old, new):
            lost.setdefault(f"{what} is gone", []).append(new.name)
        for what in new_parts(old, new):
            gained.setdefault(f"{what} is new", []).append(new.name)
    if lost:
        return _result(Outcome.REJECTED, *by_view(lost, len(after)))
    if gained:
        return _result(Outcome.NEEDS_DECISION, *by_view(gained, len(after)))
    seen = max(len(view.items) for view in after)
    return _result(
        Outcome.PASSED, f"all {seen} visible parts are still there in {len(after)} views"
    )


def lost_parts(audit: str, old: Sequence[PageView], new: PageView) -> list[str]:
    """What every reading of the old page has and the new page has not."""
    return _lost_items(audit, old, new) + _lost_entries(audit, old, new)


def match_names(audit: str, old: Iterable[str], new: Iterable[str]) -> dict[str, str]:
    """A fix for a missing name changes the key of a control. Returns its new key -> old key."""
    old, new = Counter(old), Counter(new)
    fresh = [key for key in new if key not in old]
    found: dict[str, str] = {}
    for key in (old - new).elements() if audit in NAMING else ():
        if unnamed := _UNNAMED.fullmatch(key):
            tag, target = unnamed.groups()
            for name in fresh:
                if name.startswith(f"{tag} ") and name.endswith(f" {target}"):
                    found[name] = key
                    fresh.remove(name)
                    break
    return found


def _lost_items(audit: str, old: Sequence[PageView], new: PageView) -> list[str]:
    was = always(Counter(item.key for item in view.items) for view in old)
    names = match_names(audit, was.elements(), (item.key for item in new.items))
    gone = was - Counter(names.get(item.key, item.key) for item in new.items)
    labels = {i.key: f"{i.kind} `{i.label}`" for i in old[0].items}
    return [labels[key] for key in gone]


def new_parts(old: Sequence[PageView], new: PageView) -> list[str]:
    known = [{i.key for i in view.items} for view in old]
    changes = set.union(*known) != set.intersection(*known)
    return [] if changes else [f"{i.kind} `{i.label}`" for i in new.items if i.key not in known[0]]


def _lost_entries(audit: str, old: Sequence[PageView], new: PageView) -> list[str]:
    """Compare what a screen reader finds."""
    now = Counter(new.tree)
    gone = always(Counter(view.tree) for view in old) - now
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


def always(counts: Iterable[Counter[str]]) -> Counter[str]:
    """What every reading of the unchanged page has. Clocks and random texts drop out."""
    first, *others = counts
    for other in others:
        first &= other
    return first


def _role(entry: str) -> str:
    return entry.partition(" ")[0].partition(":")[0]


def _result(outcome: Outcome, *reasons: str) -> CheckResult:
    return CheckResult(CODE, NAME, outcome, reasons)
