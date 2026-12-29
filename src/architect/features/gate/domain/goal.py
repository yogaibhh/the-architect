"""G6: did the change deliver what it promised, without causing the same problem elsewhere?"""

from __future__ import annotations

from architect.core.verdict import CheckResult, Outcome
from architect.features.gate.domain.models import Change
from architect.features.gate.domain.structure import size_of
from architect.features.scan.domain.models import Finding, Kind, ScanReport, Verdict

CODE, NAME = "G6", "Goal"


def check_goal(change: Change, before: ScanReport, after: ScanReport) -> CheckResult:
    if after.skipped and len(after.skipped) > len(before.skipped):
        problem = f"the new scan is incomplete: {after.skipped[-1].what}"
        return _result(Outcome.NEEDS_DECISION, problem)
    problems = []
    wanted = _key(change.finding)
    if _count(after, wanted) >= _count(before, wanted):
        problems.append("the finding is still there")
    old_size, new_size = (
        sum(size_of(side.trees.get(p)) for p in change.touched) for side in (change.old, change.new)
    )
    known = {_key(f) for f in before.of(Kind.DEAD_CODE)}
    uncovered = [f.symbol for f in after.of(Kind.DEAD_CODE) if _key(f) not in known]
    is_swap = change.finding.kind is Kind.DUPLICATE or bool(uncovered)
    if new_size > old_size or (new_size == old_size and is_swap):
        problems.append("the amount of code did not go down")
    problems += _new_problems(change, before, after)
    if problems:
        return _result(Outcome.REJECTED, *problems)
    if change.finding.verdict is Verdict.REVIEW and not change.doubts_accepted:
        return _result(Outcome.NEEDS_DECISION, *change.finding.doubts)
    notes = [f"the finding is gone and the code is {1 - new_size / old_size:.1%} smaller"]
    if uncovered:
        notes.append(f"now also unused, for a next change: {', '.join(uncovered[:5])}")
    return _result(Outcome.PASSED, *notes)


def _new_problems(change: Change, before: ScanReport, after: ScanReport) -> list[str]:
    known = {_key(f) for f in before.of(Kind.DUPLICATE)}
    touched = set(change.touched)
    fresh = [
        f
        for f in after.of(Kind.DUPLICATE)
        if _key(f) not in known and touched & {p.path for p in f.locations}
    ]
    problems = [f"new duplicate: {f.symbol} ({f.title})" for f in fresh]
    if len(after.of(Kind.COMPLEXITY)) > len(before.of(Kind.COMPLEXITY)):
        problems.append("one more function is now too complex")
    return problems


def _count(report: ScanReport, wanted: tuple) -> int:
    return sum(_key(f) == wanted for f in report.findings)


def _key(finding: Finding) -> tuple:
    paths = tuple(sorted({p.path for p in finding.locations}))
    return finding.kind, finding.symbol, finding.title, paths


def _result(outcome: Outcome, *reasons: str) -> CheckResult:
    return CheckResult(CODE, NAME, outcome, reasons)
