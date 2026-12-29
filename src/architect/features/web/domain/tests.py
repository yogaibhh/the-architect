"""W3: do the repo's own tests still say the same?"""

from __future__ import annotations

from collections.abc import Sequence

from architect.core.verdict import CheckResult, Outcome
from architect.features.web.domain.models import TestReport

CODE, NAME = "W3", "Tests"


def check_tests(
    before: Sequence[TestReport], after: TestReport, *, touches_components: bool
) -> CheckResult:
    if before[0].outcomes is None:
        return _without_tests(before[0].problem, touches_components)
    stable = set.intersection(*(report.passing for report in before))
    if not stable:
        return _without_tests("no test passes before the change", touches_components)
    if after.outcomes is None:
        return _result(Outcome.REJECTED, f"the tests no longer run: {after.problem}")
    broken = []
    for name in sorted(stable):
        now = after.outcomes.get(name, "missing")
        if now != "passed":
            broken.append(f"{name} passed before, now {now}")
    if broken:
        more = [f"and {len(broken) - 3} more"] if len(broken) > 3 else []
        return _result(Outcome.REJECTED, *broken[:3], *more)
    ignored = len(set().union(*(r.outcomes or {} for r in before)) - stable)
    note = [f"{ignored} tests ignored, they did not pass every time before"] if ignored else []
    return _result(Outcome.PASSED, f"{len(stable)} tests still pass", *note)


def _without_tests(why: str, touches_components: bool) -> CheckResult:
    if touches_components:
        return _result(Outcome.NEEDS_DECISION, f"a component changed, but {why}")
    return _result(Outcome.NOT_NEEDED, f"{why}, and no component changed")


def _result(outcome: Outcome, *reasons: str) -> CheckResult:
    return CheckResult(CODE, NAME, outcome, reasons)
