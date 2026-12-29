"""What a scan produces. Nothing here reads files or runs tools."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import StrEnum


class Kind(StrEnum):
    DEAD_CODE = "dead-code"
    DUPLICATE = "duplicate"
    COMPLEXITY = "complexity"
    SECURITY = "security"


class Verdict(StrEnum):
    CANDIDATE = "candidate"
    """Every proof agrees and no doubt was found. Still a proposal, not a fact."""
    REVIEW = "needs-review"
    """At least one reason to believe the code matters. A person decides."""
    REPORT_ONLY = "report-only"
    """Shown for information. The Architect never edits these by itself."""


class Role(StrEnum):
    SOURCE = "source"
    TEST = "test"
    SUPPORT = "support"


@dataclass(frozen=True, order=True)
class Location:
    path: str
    line: int
    end_line: int

    def __str__(self) -> str:
        return f"{self.path}:{self.line}"


@dataclass(frozen=True)
class Finding:
    kind: Kind
    verdict: Verdict
    title: str
    symbol: str
    locations: tuple[Location, ...]
    proofs: tuple[str, ...] = ()
    doubts: tuple[str, ...] = ()
    detail: str = ""
    occurrence: int = 1
    """1 for the first finding of its sort in a file, 2 for the next, and so on."""

    @property
    def id(self) -> str:
        """Stable across line shifts, so later runs can recognise the same finding."""
        paths = ",".join(sorted({loc.path for loc in self.locations}))
        raw = f"{self.kind}|{self.symbol}|{paths}|{self.title}|{self.occurrence}"
        return hashlib.sha256(raw.encode()).hexdigest()[:10]


@dataclass(frozen=True)
class Skipped:
    """Something that was not checked. It must never look like a clean result."""

    what: str
    reason: str


@dataclass(frozen=True)
class ScanReport:
    root: str
    commit: str | None
    dirty: bool
    source_files: int
    source_lines: int
    test_files: int
    findings: tuple[Finding, ...]
    skipped: tuple[Skipped, ...] = ()
    options: dict[str, object] = field(default_factory=dict)

    def of(self, kind: Kind, verdict: Verdict | None = None) -> list[Finding]:
        return [
            f for f in self.findings if f.kind is kind and (verdict is None or f.verdict is verdict)
        ]
