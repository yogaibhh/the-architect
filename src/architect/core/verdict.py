"""What every gate says about a change, whatever kind of code it judges."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class Outcome(StrEnum):
    """Result of one check."""

    PASSED = "passed"
    REJECTED = "rejected"
    NEEDS_DECISION = "needs-decision"
    """No fault found, but something could not be proved. Never the same as passed."""
    NOT_NEEDED = "not-needed"


class Status(StrEnum):
    """Result of the whole gate."""

    ACCEPTED = "accepted"
    REJECTED = "rejected"
    NEEDS_DECISION = "needs-decision"
    NOT_FINISHED = "not-finished"
    """A tool or limit got in the way. This says nothing about the change itself."""


@dataclass(frozen=True)
class CheckResult:
    code: str
    name: str
    outcome: Outcome
    reasons: tuple[str, ...] = ()
    final: bool = False
    """Stop here, even without a rejection."""


@dataclass(frozen=True)
class Judgement:
    status: Status
    checks: tuple[CheckResult, ...]
    problem: str = ""

    @property
    def reasons(self) -> tuple[str, ...]:
        """Why the change was not simply accepted, with what rejected it first."""
        if self.problem:
            return (self.problem,)
        order = (Outcome.REJECTED, Outcome.NEEDS_DECISION)
        return tuple(r for o in order for c in self.checks if c.outcome is o for r in c.reasons)

    @property
    def decided_by(self) -> str | None:
        wanted = {
            Status.REJECTED: Outcome.REJECTED,
            Status.NEEDS_DECISION: Outcome.NEEDS_DECISION,
        }.get(self.status)
        return next((c.code for c in self.checks if wanted and c.outcome is wanted), None)


@dataclass(frozen=True)
class FileChange:
    path: str
    status: str
    """A for added, M for modified, D for deleted, T for a changed file type."""
    added: int
    deleted: int
    is_regular: bool
    old_lines: frozenset[int] = frozenset()
    """Lines of the old file that were changed or removed."""


def status_of(checks: Iterable[CheckResult]) -> Status:
    outcomes = {c.outcome for c in checks}
    if Outcome.REJECTED in outcomes:
        return Status.REJECTED
    if Outcome.NEEDS_DECISION in outcomes:
        return Status.NEEDS_DECISION
    return Status.ACCEPTED
