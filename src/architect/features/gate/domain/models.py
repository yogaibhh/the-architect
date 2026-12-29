"""What goes into the gate and what comes out."""

from __future__ import annotations

import ast
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from architect.features.scan.domain.models import Finding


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
        """Why the change was not simply accepted."""
        if self.problem:
            return (self.problem,)
        blocking = (Outcome.REJECTED, Outcome.NEEDS_DECISION)
        return tuple(r for c in self.checks if c.outcome in blocking for r in c.reasons)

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


@dataclass(frozen=True)
class TestRun:
    """One run of the test suite, as recorded by the probe."""

    __test__ = False  # Not a test class, whatever its name suggests to pytest.

    outcomes: Mapping[str, str]
    lines: Mapping[str, frozenset[int]] = field(default_factory=dict)
    """Path -> lines that ran."""
    calls: Mapping[str, list[list]] = field(default_factory=dict)
    """`path::function` -> shapes of the arguments it was called with."""
    modules: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Baseline:
    """How the code behaved before the change."""

    stable: Mapping[str, str]
    unstable: tuple[str, ...]
    """Tests whose result differs between runs of the same code."""
    lines: Mapping[str, frozenset[int]]
    calls: Mapping[str, list[list]]
    modules: frozenset[str] = frozenset()
    """Modules of this repo that the tests loaded."""
    seconds: float = 0
    """How long the slowest run took."""

    @property
    def passing(self) -> set[str]:
        return {name for name, outcome in self.stable.items() if outcome in {"passed", "xfailed"}}


@dataclass(frozen=True)
class Version:
    """The Python files of one side of the change."""

    texts: Mapping[str, str]
    trees: Mapping[str, ast.Module]
    unreadable: Mapping[str, str] = field(default_factory=dict)
    """Path -> why it cannot be parsed."""


@dataclass(frozen=True)
class Change:
    """A patch together with the finding it promises to fix."""

    finding: Finding
    files: tuple[FileChange, ...]
    allowed: frozenset[str]
    old: Version
    new: Version
    is_app: bool
    doubts_accepted: bool = False

    @property
    def symbols(self) -> set[str]:
        return set(self.finding.symbol.replace(" ~ ", " = ").split(" = "))

    @property
    def touched(self) -> list[str]:
        """Python source files that exist on at least one side."""
        return [f.path for f in self.files if f.path in self.old.trees or f.path in self.new.trees]
