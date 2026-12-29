"""W2: does it still build, and does it leave the checkers alone?"""

from __future__ import annotations

import re

from architect.core.verdict import CheckResult, Outcome
from architect.features.web.domain.models import WebChange

CODE, NAME = "W2", "Static"

_SILENCERS = re.compile(
    r"(?:eslint|oxlint|stylelint)-disable|biome-ignore|@ts-(?:ignore|expect-error|nocheck)"
)
_SNIFFERS = re.compile(
    r"\bwebdriver\b|lighthouse|headless|\buserAgent(?:Data)?\b|\baxe\b", re.IGNORECASE
)


def check_lines(change: WebChange) -> CheckResult | None:
    """Look for lines that fool a checker instead of fixing the page."""
    reasons = []
    for pattern, what in ((_SILENCERS, "silences a checker"), (_SNIFFERS, "looks at who visits")):
        found = {True: [], False: []}
        for line in change.lines:
            found[line.is_added] += [(line.path, hit) for hit in pattern.findall(line.text)]
        for path, hit in found[True]:
            if (path, hit) in found[False]:
                found[False].remove((path, hit))  # Moved, not new.
            else:
                reasons.append(f"{path} {what}: `{hit}`")
    return CheckResult(CODE, NAME, Outcome.REJECTED, tuple(reasons[:3])) if reasons else None


def judge_build(build_error: str | None, lint: tuple[bool | None, bool | None, str]) -> CheckResult:
    """`lint` holds the result before the change, the result after it, and its last words."""
    if build_error is not None:
        reason = f"the app no longer builds: {build_error}"
        return CheckResult(CODE, NAME, Outcome.REJECTED, (reason,))
    before, after, message = lint
    if before is None:
        return CheckResult(CODE, NAME, Outcome.PASSED, ("it builds, there is no lint script",))
    if before is False:
        reason = "lint already failed before the change, so it proves nothing"
        return CheckResult(CODE, NAME, Outcome.NEEDS_DECISION, (reason,))
    if not after:
        return CheckResult(CODE, NAME, Outcome.REJECTED, (f"lint fails now: {message}",))
    return CheckResult(CODE, NAME, Outcome.PASSED, ("it builds and lint passes",))
