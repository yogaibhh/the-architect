"""What goes into the gate and what comes out."""

from __future__ import annotations

import ast
from collections.abc import Mapping
from dataclasses import dataclass, field

from architect.core.verdict import FileChange
from architect.features.scan.domain.models import Finding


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
