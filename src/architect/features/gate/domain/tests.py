"""G3: do the tests still say what they said before, and do they look at this code at all?"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from architect.core.verdict import CheckResult, Outcome
from architect.features.gate.domain.models import Baseline, Change, TestRun
from architect.features.gate.domain.structure import is_pure_removal
from architect.features.scan.domain.models import Kind

CODE, NAME = "G3", "Tests"
MIN_COVERAGE = 0.8
_GOOD = {"passed", "xfailed"}
_SHOWN = 5


def check_evidence(baseline: Baseline, change: Change) -> CheckResult | None:
    """Judge what the tests can prove about this change. None means enough to go on."""
    if not baseline.passing:
        return _result(
            Outcome.NEEDS_DECISION, "no test passes before the change, so none protects it"
        )
    ran = [(f.path, line) for f in change.files for line in _body_lines_changed(f, change)]
    hit = [(path, line) for path, line in ran if line in baseline.lines.get(path, ())]
    if _is_dead_function(change) and hit:
        path, line = hit[0]
        return _result(Outcome.REJECTED, f"tests run this code, so it is not dead: {path}:{line}")
    if _needs_coverage(change) and len(hit) < MIN_COVERAGE * len(ran):
        share = f"{len(hit)} of {len(ran)} changed lines"
        return _result(
            Outcome.REJECTED, f"tests run only {share}, add tests for the old code first"
        )
    unseen = [p for p in change.touched if p in change.old.trees and p not in baseline.lines]
    if unseen:
        return _result(Outcome.NEEDS_DECISION, f"no test loads {', '.join(unseen)}")
    return None


def compare_tests(baseline: Baseline, after: TestRun) -> CheckResult:
    known = set(baseline.stable) | set(baseline.unstable)
    fresh = {n: o for n, o in after.outcomes.items() if n not in known}
    renamed = _renamed(baseline.passing - set(after.outcomes), fresh)
    problems = []
    for name in sorted(baseline.passing - renamed):
        now = after.outcomes.get(name)
        if now not in _GOOD:
            problems.append(f"{name} passed before, now {now or 'missing'}")
    problems += [f"new test {n}: {o}" for n, o in sorted(fresh.items()) if o not in _GOOD]
    if problems:
        extra = [f"and {len(problems) - _SHOWN} more"] if len(problems) > _SHOWN else []
        return _result(Outcome.REJECTED, *problems[:_SHOWN], *extra)
    notes = [f"{len(baseline.passing)} tests still pass"]
    if len(fresh) > len(renamed):
        notes.append(f"{len(fresh) - len(renamed)} new tests pass")
    if failing := sum(o in {"failed", "error"} for o in baseline.stable.values()):
        notes.append(f"{failing} tests already failed before the change")
    if baseline.unstable:
        notes.append(f"{len(baseline.unstable)} tests ignored, their result changes by itself")
    return _result(Outcome.PASSED, *notes)


def _renamed(missing: set[str], fresh: Mapping[str, str]) -> set[str]:
    """Missing cases of a parametrized test that came back under another label.

    Labels often contain a function's name, which changes when a copy becomes an alias. The
    same test function must still have at least as many cases, or one was really lost.
    """
    lost = Counter(name.partition("[")[0] for name in missing if "[" in name)
    back = Counter(name.partition("[")[0] for name in fresh if "[" in name)
    return {n for n in missing if "[" in n and back[base := n.partition("[")[0]] >= lost[base]}


def function_lines(text: str) -> set[int]:
    """Lines inside functions that hold real instructions."""
    found: set[int] = set()
    queue = [compile(text, "<old>", "exec", dont_inherit=True)]
    while queue:
        code = queue.pop()
        queue += [c for c in code.co_consts if hasattr(c, "co_code")]
        if code.co_flags & 0x02:  # CO_NEWLOCALS: a function, not a module or class body.
            found |= {line for *_, line in code.co_lines() if line and line != code.co_firstlineno}
    return found


def _body_lines_changed(file, change: Change) -> list[int]:
    text = change.old.texts.get(file.path)
    return sorted(file.old_lines & function_lines(text)) if text else []


def _is_dead_function(change: Change) -> bool:
    dead = {"unused function", "unused method", "unused class", "unused property"}
    return change.finding.kind is Kind.DEAD_CODE and change.finding.title in dead


def _needs_coverage(change: Change) -> bool:
    """Merged code needs tests. Dead code does not, unless more than the dead part changed."""
    if change.finding.kind is not Kind.DEAD_CODE:
        return True
    return not all(
        is_pure_removal(
            change.old.trees[path],
            change.new.trees[path],
            [p for p in change.finding.locations if p.path == path],
        )
        for path in change.touched
        if path in change.old.trees and path in change.new.trees
    )


def _result(outcome: Outcome, *reasons: str) -> CheckResult:
    return CheckResult(CODE, NAME, outcome, reasons)
