"""Judge hand-made patches for public repos and compare each verdict with its label.

    python bench/gate_check/run.py round1 --repos FOLDER --pythons FOLDER --out FILE

Every case has a label that was written down before the gate ran. A witness is a small piece of
code that must give another result after a broken patch and the same result after a good one.
Cases whose witness disagrees with the label are reported as mislabeled, not silently dropped.
"""

from __future__ import annotations

import argparse
import importlib
import json
import subprocess
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from architect.features.gate.data.workspace import clone, temporary_folder
from architect.features.gate.service import GateOptions, prepare

GOOD, BROKEN = "good", "broken"


@dataclass(frozen=True)
class Repo:
    name: str
    url: str
    commit: str
    is_app: bool
    tests: tuple[str, ...] = ()


@dataclass(frozen=True)
class Case:
    id: str
    repo: str
    finding: str
    label: str
    what: str
    edits: tuple[tuple[str, ...], ...]
    """(file, old, new) or (file, start, end, new) to replace all text from start up to end.
    An empty end means the end of the file."""
    witness: str
    line: int = 0
    """Picks one finding when several share a symbol."""


def make_patch(source: Path, commit: str, case: Case, folder: Path) -> tuple[Path, Path]:
    """Return the patch and a folder with the patched code."""
    patched = clone(source, commit, folder / f"patched-{case.id}")
    for path, *change in case.edits:
        file = patched / path
        text = file.read_bytes().decode("utf-8")
        if len(change) == 3:
            start, end, new = change
            begin = text.index(start)
            old = text[begin : text.index(end, begin + len(start)) if end else None]
        else:
            old, new = change
        if text.count(old) != 1:
            raise ValueError(f"{case.id}: found {text.count(old)} times in {path}: {old[:60]!r}")
        file.write_bytes(text.replace(old, new).encode("utf-8"))
    diff = subprocess.run(["git", "diff", "--binary"], cwd=patched, capture_output=True, check=True)
    patch = folder / f"{case.id}.diff"
    patch.write_bytes(diff.stdout)
    return patch, patched


def observe(python: Path, folder: Path, witness: str) -> str:
    code = f"import sys; sys.path.insert(0, {str(folder)!r})\n{witness}"
    done = subprocess.run(
        [str(python), "-I", "-c", code], cwd=folder, capture_output=True, text=True, timeout=60
    )
    return done.stdout.strip() if done.returncode == 0 else done.stderr.strip().splitlines()[-1]


def judge_cases(repo: Repo, cases: list[Case], repos: Path, pythons: Path) -> list[dict]:
    python = pythons / repo.name / "Scripts" / "python.exe"
    if not python.exists():
        python = pythons / repo.name / "bin" / "python"
    rows = []
    with temporary_folder() as folder:
        options = GateOptions(is_app=repo.is_app, python=python, tests=repo.tests, baseline_runs=2)
        gate = prepare(repos / repo.name, folder, options)
        if not gate.commit.startswith(repo.commit):
            raise ValueError(f"{repo.name} is at {gate.commit}, the cases are for {repo.commit}")
        for case in cases:
            patch, patched = make_patch(repos / repo.name, gate.commit, case, folder)
            before, after = (observe(python, p, case.witness) for p in (gate.before, patched))
            (finding,) = [
                f
                for f in gate.report.findings
                if f.symbol == case.finding and case.line in (0, f.locations[0].line)
            ]
            start = time.perf_counter()
            # Doubts count as approved, so the gate cannot hide behind "a person must decide".
            judgement = gate.judge(patch, finding, doubts_accepted=True)
            rows.append(
                {
                    "id": case.id,
                    "repo": repo.name,
                    "label": case.label,
                    "what": case.what,
                    "verdict": finding.verdict,
                    "label_confirmed": (before == after) is (case.label == GOOD),
                    "witness": [before[:200], after[:200]],
                    "status": judgement.status,
                    "decided_by": judgement.decided_by,
                    "reasons": list(judgement.reasons),
                    "problem": judgement.problem,
                    "checks": {c.code: [c.outcome, *c.reasons] for c in judgement.checks},
                    "seconds": round(time.perf_counter() - start, 1),
                }
            )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("round")
    parser.add_argument("--repos", type=Path, required=True)
    parser.add_argument("--pythons", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", nargs="*", default=[])
    parser.add_argument("--share", type=int, default=5, help="cases per parallel worker")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    module = importlib.import_module(args.round)
    jobs = []
    for repo in module.REPOS:
        cases = [c for c in module.CASES if c.repo == repo.name]
        cases = [c for c in cases if not args.only or c.id in args.only]
        jobs += [(repo, cases[i : i + args.share]) for i in range(0, len(cases), args.share)]
    rows, failures = [], []
    # Separate processes, because some analysis libraries keep global state.
    with ProcessPoolExecutor(args.workers, initializer=_find_rounds) as pool:
        futures = {pool.submit(judge_cases, r, c, args.repos, args.pythons): c for r, c in jobs}
        for future in as_completed(futures):
            ids = [case.id for case in futures[future]]
            try:
                rows += future.result()
                print("done:", *ids, flush=True)
            except Exception:
                failures.append(ids)
                print("runner failed:", *ids, traceback.format_exc(), sep="\n", flush=True)
            order = [case.id for case in module.CASES]
            rows.sort(key=lambda row: order.index(row["id"]))
            args.out.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    for row in rows:
        print(describe(row))
    if failures:
        sys.exit(f"no verdict for: {failures}")


def describe(row: dict) -> str:
    why = (row["reasons"] or [row["problem"]])[0] if row["status"] != "accepted" else ""
    mark = "" if row["label_confirmed"] else "  MISLABELED"
    by = row["decided_by"] or ""
    start = f"{row['id']:<4}{row['label']:<8}{row['status']:<16}{by:<4}{row['seconds']:>5}s"
    return f"{start}  {why[:150]}{mark}"


def _find_rounds() -> None:
    sys.path.insert(0, str(Path(__file__).parent))


if __name__ == "__main__":
    _find_rounds()
    main()
