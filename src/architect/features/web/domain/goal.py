"""W5: is the finding really gone, without a new one in its place?"""

from __future__ import annotations

from collections.abc import Sequence

from architect.core.verdict import CheckResult, Outcome
from architect.features.web.domain.audits import NAMING
from architect.features.web.domain.models import AuditRun, Item, ItemKind, PageView, WebFinding

CODE, NAME = "W5", "Goal"
_MOST = 0.8


def check_page(
    finding: WebFinding, before: tuple[PageView, ...], after: tuple[PageView, ...]
) -> list[str]:
    """Prove the fix from the page itself. Lighthouse gives a full score to some fake fixes."""
    problems = _harder_to_read(before, after)
    if finding.id == "color-contrast":
        problems += _still_hard_to_read(finding, after)
    if finding.id == "landmark-one-main":
        problems += _wrong_main(after)
    return problems


def check_goal(
    finding: WebFinding, before: Sequence[AuditRun], after: Sequence[AuditRun]
) -> CheckResult:
    remaining = [run for run in after if finding.id in run.failed]
    if remaining:
        modes = " and ".join(dict.fromkeys(run.mode for run in remaining))
        return _result(Outcome.REJECTED, f"`{finding.id}` still fails in {modes} mode")
    reasons = []
    for mode in dict.fromkeys(run.mode for run in after):
        old = [run for run in before if run.mode is mode]
        new = [run for run in after if run.mode is mode]
        known = {name for run in old for name in run.failed}
        for name in sorted({name for run in new for name in run.failed} - known):
            reasons.append(f"`{name}` fails now in {mode} mode, it passed before")
        if (low := min(r.score for r in new)) < (high := min(r.score for r in old)):
            reasons.append(f"the score in {mode} mode went from {high} to {low}")
    if reasons:
        return _result(Outcome.REJECTED, *reasons)
    scores = ", ".join(
        f"{mode} {min(r.score for r in before if r.mode is mode)} to "
        f"{min(r.score for r in after if r.mode is mode)}"
        for mode in dict.fromkeys(run.mode for run in after)
    )
    note = f"gone in {len(after)} of {len(after)} runs, score {scores}"
    if finding.id in NAMING:
        ask = "the names exist now, but only a person can say whether they are right"
        return _result(Outcome.NEEDS_DECISION, ask, note)
    return _result(Outcome.PASSED, note)


def rejected(problems: list[str]) -> CheckResult:
    more = [f"and {len(problems) - 3} more"] if len(problems) > 3 else []
    return _result(Outcome.REJECTED, *problems[:3], *more)


def _harder_to_read(before: tuple[PageView, ...], after: tuple[PageView, ...]) -> list[str]:
    """Text that was fine and is not any more, for example only in dark mode."""
    problems = []
    for old, new in zip(before, after, strict=True):
        fine = {item.key for item in _texts(old) if item.is_readable}
        fine -= {item.key for item in _texts(old) if not item.is_readable}
        problems += [_contrast(i, new, "is hard to read now") for i in _bad(new) if i.key in fine]
    return problems


def _still_hard_to_read(finding: WebFinding, after: tuple[PageView, ...]) -> list[str]:
    wanted = {place.text for place in finding.places if place.text}
    targets = [
        (item, view)
        for view in after
        for item in _texts(view)
        if any(item.key == text or item.key in text for text in wanted)
    ]
    if not targets:
        return ["the text of the finding could not be measured on the new page"]
    return [_contrast(i, view, "is still hard to read") for i, view in targets if not i.is_readable]


def _wrong_main(after: tuple[PageView, ...]) -> list[str]:
    problems = []
    for view in after:
        if view.mains != 1:
            problems.append(f"there are {view.mains} visible `<main>` parts at {view.name}")
            continue
        content = [item for item in _texts(view) if item.region != "around"]
        inside = [item for item in content if item.region == "main"]
        letters = sum(len(item.key) for item in content)
        share = sum(len(item.key) for item in inside) / letters if letters else 0
        if share < _MOST:
            problems.append(f"`<main>` holds only {share:.0%} of the content at {view.name}")
        elif any(item.is_heading and item.region == "loose" for item in content):
            problems.append(f"the main heading is outside `<main>` at {view.name}")
    return problems


def _texts(view: PageView) -> list[Item]:
    return [item for item in view.items if item.kind is ItemKind.TEXT]


def _bad(view: PageView) -> list[Item]:
    return [item for item in _texts(view) if not item.is_readable]


def _contrast(item: Item, view: PageView, what: str) -> str:
    numbers = f"contrast {item.contrast}, needs {item.needed}"
    return f"`{item.label}` {what} at {view.name}: {numbers}"


def _result(outcome: Outcome, *reasons: str) -> CheckResult:
    return CheckResult(CODE, NAME, outcome, reasons)
