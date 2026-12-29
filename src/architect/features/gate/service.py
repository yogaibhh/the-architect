"""Judge patches against one commit of one repo."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from architect.core.process import ToolError, ToolTimeout
from architect.features.gate.data.api import check_api
from architect.features.gate.data.behaviour import check_behaviour
from architect.features.gate.data.sandbox import RunDied, Sandbox, check_python, find_python
from architect.features.gate.data.static import check_static
from architect.features.gate.data.test_runner import measure_baseline, run_tests
from architect.features.gate.data.workspace import (
    PatchError,
    apply_patch,
    clean_commit,
    clone,
    read_version,
)
from architect.features.gate.domain.goal import check_goal
from architect.features.gate.domain.models import (
    Baseline,
    Change,
    CheckResult,
    Judgement,
    Outcome,
    Status,
    Version,
)
from architect.features.gate.domain.scope import check_scope
from architect.features.gate.domain.tests import check_evidence, compare_tests
from architect.features.scan.domain.models import Finding, Kind, ScanReport
from architect.features.scan.service import scan

_SCANNED = (Kind.DEAD_CODE, Kind.DUPLICATE, Kind.COMPLEXITY)


@dataclass(frozen=True)
class GateOptions:
    is_app: bool = False
    python: Path | None = None
    """The Python that has the repo's dependencies. Default: the repo's own .venv."""
    tests: tuple[str, ...] = ()
    """Extra pytest arguments, such as a folder. Default: whatever the repo configures."""
    baseline_runs: int = 3
    timeout: float = 600


@dataclass(frozen=True)
class Gate:
    """A repo that has been measured and is ready to judge patches."""

    commit: str
    options: GateOptions
    before: Path
    folder: Path
    sandbox: Sandbox
    version: Version
    report: ScanReport
    baseline: Baseline
    pytest_args: list[str] = field(default_factory=list)

    def finding(self, finding_id: str) -> Finding:
        for finding in self.report.findings:
            if finding.id == finding_id:
                return finding
        raise KeyError(f"there is no finding {finding_id} in commit {self.commit[:10]}")

    def judge(
        self,
        patch: Path,
        finding: Finding,
        *,
        also_allowed: Iterable[str] = (),
        doubts_accepted: bool = False,
    ) -> Judgement:
        """Run every check in order and stop at the first rejection."""
        checks: list[CheckResult] = []
        after = self.folder / f"after-{time.time_ns()}"
        try:
            clone(self.before, self.commit, after)
            files = apply_patch(after, patch.resolve())
            change = Change(
                finding=finding,
                files=files,
                allowed=frozenset({p.path for p in finding.locations} | set(also_allowed)),
                old=self.version,
                new=read_version(after),
                is_app=self.options.is_app,
                doubts_accepted=doubts_accepted,
            )
            for check in self._checks(change, after):
                checks.append(check())
                if checks[-1].outcome is Outcome.REJECTED or checks[-1].final:
                    break
        except PatchError as exc:
            checks.append(CheckResult("G1", "Scope", Outcome.REJECTED, (str(exc),)))
        except ToolError as exc:
            return Judgement(Status.NOT_FINISHED, tuple(checks), str(exc))
        return Judgement(_status(checks), tuple(checks))

    def _checks(self, change: Change, after: Path) -> list[Callable[[], CheckResult]]:
        return [
            lambda: check_scope(change),
            lambda: check_static(change, self.baseline, self.sandbox, self.before, after),
            lambda: self._check_tests(change, after),
            lambda: check_api(change, self.before, after),
            lambda: check_behaviour(change, self.baseline, self.sandbox, self.before, after),
            lambda: check_goal(change, self.report, _scan(after, self.options)),
        ]

    def _check_tests(self, change: Change, after: Path) -> CheckResult:
        evidence = check_evidence(self.baseline, change)
        if evidence and evidence.outcome is Outcome.REJECTED:
            return evidence
        limit = max(60, 5 * self.baseline.seconds)
        paths = list(change.new.trees)
        try:
            run = run_tests(self.sandbox, after, paths, self.pytest_args, limit)
        except (RunDied, ToolTimeout) as exc:
            reason = f"the tests finished before the change, but not after it: {exc}"
            return CheckResult("G3", "Tests", Outcome.REJECTED, (reason,))
        result = compare_tests(self.baseline, run)
        return evidence if evidence and result.outcome is Outcome.PASSED else result


def prepare(repo: Path, folder: Path, options: GateOptions) -> Gate:
    """Copy the repo into `folder` and measure how it behaves today."""
    repo = repo.resolve()
    commit = clean_commit(repo)
    python = find_python(repo, options.python)
    before = clone(repo, commit, folder / "before")
    version = read_version(before)
    report = _scan(before, options)
    scratch = folder / "scratch"
    scratch.mkdir()
    sandbox = Sandbox(python, scratch, options.timeout)
    args = [*check_python(sandbox, before), *options.tests]
    baseline = measure_baseline(sandbox, before, list(version.trees), args, options.baseline_runs)
    return Gate(commit, options, before, folder, sandbox, version, report, baseline, args)


def _scan(root: Path, options: GateOptions) -> ScanReport:
    return scan(root, is_app=options.is_app, kinds=_SCANNED)


def _status(checks: list[CheckResult]) -> Status:
    outcomes = {c.outcome for c in checks}
    if Outcome.REJECTED in outcomes:
        return Status.REJECTED
    if Outcome.NEEDS_DECISION in outcomes:
        return Status.NEEDS_DECISION
    return Status.ACCEPTED
