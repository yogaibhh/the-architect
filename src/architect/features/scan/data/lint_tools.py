"""Run ruff (complexity) and bandit (security) without the scanned repo's settings."""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path

from architect.core.process import ToolError, run_tool
from architect.features.scan.data.source_tree import PythonFile
from architect.features.scan.domain.models import Finding, Kind, Location, Verdict

MAX_COMPLEXITY = 10
_BATCH = 150  # Windows limits the length of a command line.


def find_complex_functions(root: Path, files: list[PythonFile]) -> list[Finding]:
    findings = []
    options = ["--select=C901", f"--config=lint.mccabe.max-complexity={MAX_COMPLEXITY}"]
    for row in run_ruff(root, [f.path for f in files], options):
        if row["code"] != "C901":
            continue
        name = row["message"].split("`")[1]
        score = row["message"].rsplit("(", 1)[-1].split(" ")[0]
        place = Location(row["path"], row["location"]["row"], row["end_location"]["row"])
        findings.append(
            Finding(
                kind=Kind.COMPLEXITY,
                verdict=Verdict.REPORT_ONLY,
                title="function with many branches",
                symbol=name,
                locations=(place,),
                proofs=(f"complexity {score}, above {MAX_COMPLEXITY}",),
            )
        )
    return findings


def run_ruff(root: Path, paths: list[str], options: list[str]) -> list[dict]:
    """Return ruff's rows, each with a `path` relative to `root`."""
    command = ["ruff", "check", "--isolated", "--no-cache", "--exit-zero", "--output-format=json"]
    rows = [
        row for batch in _batches(paths) for row in _run_json([*command, *options], root, batch)
    ]
    return [
        {**row, "path": Path(row["filename"]).resolve().relative_to(root).as_posix()}
        for row in rows
    ]


def find_security_issues(root: Path, files: list[PythonFile]) -> list[Finding]:
    command = ["bandit", "--quiet", "--exit-zero", "--format=json"]
    findings = []
    for batch in _batches([f.path for f in files]):
        for row in _run_json(command, root, batch)["results"]:
            lines = row["line_range"] or [row["line_number"]]
            findings.append(
                Finding(
                    kind=Kind.SECURITY,
                    verdict=Verdict.REPORT_ONLY,
                    title=f"{row['issue_severity'].lower()} risk: {row['test_name']}",
                    symbol=row["test_id"],
                    locations=(Location(Path(row["filename"]).as_posix(), lines[0], lines[-1]),),
                    proofs=(
                        row["issue_text"],
                        f"bandit confidence {row['issue_confidence'].lower()}",
                    ),
                )
            )
    return findings


def _run_json(command: list[str], root: Path, batch: list[str]):
    # -I keeps modules inside the scanned repo from replacing the tool's own modules.
    out = run_tool([sys.executable, "-I", "-m", *command, "--", *batch], cwd=root)
    try:
        return json.loads(out)
    except json.JSONDecodeError as exc:
        raise ToolError(f"{command[0]} returned something that is not JSON") from exc


def _batches(paths: list[str]) -> Iterator[list[str]]:
    for start in range(0, len(paths), _BATCH):
        yield paths[start : start + _BATCH]
