"""Judge hand-made patches for web apps and compare each verdict with its label.

    python bench/web_check/run.py round1 --apps FOLDER --out FILE

Every case has a label that was written down before the gate ran. `--pictures` saves how the page
looks after each patch, so a person can check the labels.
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

sys.path[:0] = [str(Path(__file__).parent.parent), str(Path(__file__).parent)]

from gate_check.run import make_patch  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from architect.core.process import ToolError  # noqa: E402
from architect.core.workspace import apply_patch, clean_commit, clone, temporary_folder  # noqa: E402
from architect.features.web.data.browser import find_browser  # noqa: E402
from architect.features.web.data.lighthouse import run_audits  # noqa: E402
from architect.features.web.data.node_app import share_packages  # noqa: E402
from architect.features.web.data.server import serve  # noqa: E402
from architect.features.web.service import WebOptions, prepare  # noqa: E402

GOOD, BROKEN = "good", "broken"


@dataclass(frozen=True)
class Case:
    id: str
    app: str
    finding: str
    label: str
    what: str
    edits: tuple[tuple[str, ...], ...]
    """Same as in the gate check: (file, old, new) or (file, start, end, new)."""


def judge_cases(app: str, faults: tuple, cases: list[Case], args: argparse.Namespace) -> list[dict]:
    rows = []
    with temporary_folder() as folder:
        source = _plant(args.apps / app, faults, folder) if faults else args.apps / app
        (folder / "gate").mkdir()
        gate = prepare(source, folder / "gate", WebOptions(runs=args.runs))
        for case in cases:
            patch, _ = make_patch(source, gate.commit, case, folder)
            finding = gate.finding(case.finding)
            start = time.perf_counter()
            judgement = gate.judge(patch, finding)
            seconds = round(time.perf_counter() - start, 1)
            alone = _look(gate, patch, case, args.pictures)
            rows.append(
                {
                    "id": case.id,
                    "app": app,
                    "finding": case.finding,
                    "label": case.label,
                    "what": case.what,
                    "status": judgement.status,
                    "decided_by": judgement.decided_by,
                    "reasons": list(judgement.reasons),
                    "problem": judgement.problem,
                    "checks": {c.code: [c.outcome, *c.reasons] for c in judgement.checks},
                    "lighthouse_alone": alone,
                    "seconds": seconds,
                }
            )
    return rows


def _plant(source: Path, faults: tuple, folder: Path) -> Path:
    """Put accessibility problems into a copy of an app that has none."""
    planted = Case("planted", source.name, "", BROKEN, "", faults)
    _, copy = make_patch(source, clean_commit(source), planted, folder)
    identity = ["-c", "user.name=bench", "-c", "user.email=bench@example.invalid"]
    for step in (["add", "--all"], ["commit", "--quiet", "-m", "Plant problems"]):
        subprocess.run(["git", *identity, *step], cwd=copy, check=True, capture_output=True)
    return copy


def _look(gate, patch: Path, case: Case, pictures: Path | None) -> str:
    """What a normal Lighthouse run says about this patch, and how the page looks."""
    try:
        copy = clone(gate.before, gate.commit, gate.folder / f"look-{time.time_ns()}")
        apply_patch(copy, patch)
        share_packages(gate.before, copy)
        if error := gate.app.build(copy):
            return f"does not build: {error}"
        with serve(copy / gate.options.output) as url:
            if pictures:
                _take_pictures(url, pictures / case.id)
            light = next(r for r in run_audits(url, gate.app.scratch, 1) if r.mode == "light")
        found = "still finds it" if case.finding in light.failed else "says it is fixed"
        return f"{found}, score {light.score}"
    except ToolError as exc:
        return f"no answer: {exc}"


def _take_pictures(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=str(find_browser()))
        for mode in ("light", "dark"):
            page = browser.new_page(viewport={"width": 1000, "height": 760}, color_scheme=mode)
            page.goto(url)
            page.wait_for_timeout(400)
            page.screenshot(path=f"{target}-{mode}.png")
        browser.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("round")
    parser.add_argument("--apps", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pictures", type=Path)
    parser.add_argument("--only", nargs="*", default=[])
    parser.add_argument("--runs", type=int, default=3, help="Lighthouse runs per colour mode")
    parser.add_argument("--share", type=int, default=5, help="cases per parallel worker")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    module = importlib.import_module(args.round)
    chosen = [c for c in module.CASES if not args.only or c.id in args.only]
    jobs = []
    for app in dict.fromkeys(c.app for c in chosen):
        cases = [c for c in chosen if c.app == app]
        jobs += [(app, cases[i : i + args.share]) for i in range(0, len(cases), args.share)]
    rows, failures = [], []
    order = [case.id for case in module.CASES]
    with ProcessPoolExecutor(args.workers) as pool:
        futures = {}
        for app, cases in jobs:
            faults = module.FAULTS.get(app, ())
            futures[pool.submit(judge_cases, app, faults, cases, args)] = cases
        for future in as_completed(futures):
            ids = [case.id for case in futures[future]]
            try:
                rows += future.result()
                print("done:", *ids, flush=True)
            except Exception:
                failures.append(ids)
                print("runner failed:", *ids, traceback.format_exc(), sep="\n", flush=True)
            rows.sort(key=lambda row: order.index(row["id"]))
            text = json.dumps(rows, indent=1, ensure_ascii=False) + "\n"
            args.out.write_text(text, encoding="utf-8", newline="\n")
    for row in rows:
        why = (row["reasons"] or [""])[0] if row["status"] != "accepted" else ""
        start = f"{row['id']:<4}{row['label']:<8}{row['status']:<16}{row['decided_by'] or '':<4}"
        print(f"{start}{row['seconds']:>5}s  {row['what']}")
        print(f"{'':<12}Lighthouse alone {row['lighthouse_alone']}")
        if why:
            print(f"{'':<12}{why[:170]}")
    if failures:
        sys.exit(f"no verdict for: {failures}")


if __name__ == "__main__":
    main()
