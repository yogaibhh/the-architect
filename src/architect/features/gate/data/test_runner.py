"""Run the repo's tests and read what the probe recorded."""

from __future__ import annotations

import time
from pathlib import Path

from architect.core.process import Completed
from architect.features.gate.data.sandbox import RunDied, Sandbox, require_local_modules
from architect.features.gate.domain.models import Baseline, TestRun

_NO_TESTS = 5
_BROKEN_RUN = {3, 4}


def run_tests(
    sandbox: Sandbox,
    workspace: Path,
    paths: list[str],
    select: list[str],
    timeout: float | None = None,
) -> TestRun:
    args = ["-m", "pytest", "-p", "architect_probe", "-p", "no:randomly", "--maxfail=0", "-q"]
    done, result = sandbox.run_probe(workspace, [*args, *select], {}, timeout)
    if result is None or result["exit"] in _BROKEN_RUN:
        raise RunDied(f"pytest stopped before the end: {_explain(done)}")
    require_local_modules(result["modules"], paths, workspace)
    return TestRun(
        outcomes=result["outcomes"] if result["exit"] != _NO_TESTS else {},
        lines={path: frozenset(found) for path, found in result["lines"].items()},
        calls=result["calls"],
        modules=result["modules"],
    )


def _explain(done: Completed) -> str:
    lines = [*done.out.strip().splitlines(), *done.err.strip().splitlines()]
    telling = [line for line in lines if "error:" in line.lower()]
    return (telling or lines or [f"exit code {done.code}"])[-1].strip()[:300]


def measure_baseline(
    sandbox: Sandbox, workspace: Path, paths: list[str], select: list[str], runs: int
) -> Baseline:
    """Run the same tests several times and keep only results that never change."""
    results, seconds = [], []
    for _ in range(runs):
        start = time.monotonic()
        results.append(run_tests(sandbox, workspace, paths, select))
        seconds.append(time.monotonic() - start)
    names = set().union(*(r.outcomes for r in results))
    seen = {name: {r.outcomes.get(name) for r in results} for name in names}
    return Baseline(
        stable={name: next(iter(found)) for name, found in seen.items() if len(found) == 1},
        unstable=tuple(sorted(name for name, found in seen.items() if len(found) > 1)),
        lines=results[0].lines,
        calls=results[0].calls,
        seconds=max(seconds),
        modules=frozenset(
            name
            for name, file in results[0].modules.items()
            if Path(file).resolve().is_relative_to(workspace)
        ),
    )
