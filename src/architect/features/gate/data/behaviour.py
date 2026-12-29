"""G5: call the old and the new functions with the same invented inputs."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from architect.core.process import ToolTimeout
from architect.core.verdict import CheckResult, Outcome
from architect.features.gate.data.sandbox import Sandbox, module_name
from architect.features.gate.domain.behaviour import (
    INPUTS,
    MIN_USEFUL,
    Target,
    choose_targets,
    compare,
)
from architect.features.gate.domain.inputs import Unknown, make_inputs
from architect.features.gate.domain.models import Baseline, Change
from architect.features.scan.domain.models import Kind

CODE, NAME = "G5", "Behaviour"
_TIMEOUT = 120


def check_behaviour(
    change: Change, baseline: Baseline, sandbox: Sandbox, before: Path, after: Path
) -> CheckResult:
    targets, gaps = choose_targets(change)
    if not gaps and not any(t.is_required for t in targets):
        note = "no function that stays was changed"
        if change.finding.kind is Kind.DEAD_CODE:
            return CheckResult(CODE, NAME, Outcome.NOT_NEEDED, (note,))
    inputs: dict[str, list[str]] = {}
    for target in targets:
        try:
            calls = baseline.calls.get(target.key, [])
            inputs[target.key] = make_inputs(target.node, calls, INPUTS)
        except Unknown as exc:
            _note_gap(gaps, target, str(exc))
    ready = [t for t in targets if t.key in inputs]
    first = _call(sandbox, before, [(t, t.path, t.name) for t in ready], inputs, seed="0")
    again = _call(sandbox, before, [(t, t.path, t.name) for t in ready], inputs, seed="1")
    new = _call(sandbox, after, [(t, t.new_path, t.new_name) for t in ready], inputs, seed="0")

    compared, differences = [], []
    for target in ready:
        rows = [side.get(target.key, {}) for side in (first, again, new)]
        if problem := rows[0].get("problem") or rows[1].get("problem"):
            _note_gap(gaps, target, problem)
        elif "results" not in rows[2]:
            why = rows[2].get("problem", "stopped Python")
            differences.append(f"`{target.name}` worked before, now it {why}")
        else:
            result = compare(*(row["results"] for row in rows), inputs[target.key])
            if result.difference:
                differences.append(f"`{target.name}`{result.difference}")
            elif result.useful < MIN_USEFUL:
                _note_gap(gaps, target, f"only {result.useful} invented inputs were usable")
            else:
                compared.append(target.name)
    return _summarise(compared, differences, gaps)


def _summarise(compared: list[str], differences: list[str], gaps: dict[str, str]) -> CheckResult:
    if differences:
        return CheckResult(CODE, NAME, Outcome.REJECTED, tuple(differences[:3]))
    same = f"same results on up to {INPUTS} inputs: {_list(compared)}" if compared else ""
    if gaps:
        reasons = [f"`{name}` was not compared: {why}" for name, why in list(gaps.items())[:3]]
        if len(gaps) > 3:
            reasons.append(f"and {len(gaps) - 3} more functions were not compared")
        reasons += [same] if same else []
        return CheckResult(CODE, NAME, Outcome.NEEDS_DECISION, tuple(reasons))
    if not compared:
        return CheckResult(CODE, NAME, Outcome.NEEDS_DECISION, ("no function could be compared",))
    return CheckResult(CODE, NAME, Outcome.PASSED, (same,))


def _note_gap(gaps: dict[str, str], target: Target, why: str) -> None:
    if target.is_required:
        gaps[target.name] = why


def _call(
    sandbox: Sandbox,
    workspace: Path,
    places: list[tuple[Target, str, str]],
    inputs: dict[str, list[str]],
    seed: str,
) -> dict[str, dict]:
    """Run all calls on one side. A function that hangs ends the process, so carry on after it."""
    job, out = sandbox.scratch / "job.json", sandbox.scratch / "calls.jsonl"
    out.unlink(missing_ok=True)
    rows: dict[str, dict] = {}
    waiting = [
        {"key": t.key, "module": module_name(path), "name": name, "inputs": inputs[t.key]}
        for t, path, name in places
    ]
    while waiting:
        job.write_text(json.dumps(waiting), encoding="utf-8")
        extra = {"ARCHITECT_JOB": str(job), "ARCHITECT_OUT": str(out), "PYTHONHASHSEED": seed}
        try:
            sandbox.run(workspace, ["-m", "architect_calls"], extra, timeout=_TIMEOUT)
        except ToolTimeout:
            rows |= _read(out)
            break
        rows |= _read(out)
        left = [w for w in waiting if w["key"] not in rows]
        if len(left) == len(waiting):
            rows[waiting[0]["key"]] = {"problem": "stopped Python"}
            left = waiting[1:]
        waiting = left
    return rows


def _read(out: Path) -> dict[str, dict]:
    if not out.exists():
        return {}
    rows: Iterable[dict] = map(json.loads, out.read_text(encoding="utf-8").splitlines())
    return {row["key"]: row for row in rows}


def _list(names: list[str]) -> str:
    shown = ", ".join(f"`{n}`" for n in names[:4])
    return shown + (f" and {len(names) - 4} more" if len(names) > 4 else "")
