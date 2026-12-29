"""Run Lighthouse, the same pinned version that web-preflight uses."""

from __future__ import annotations

import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from architect.core.process import ToolError, run
from architect.features.web.data.browser import find_browser
from architect.features.web.domain.models import Audit, AuditRun, Mode, Place

VERSION = "13.9.1"
_TIMEOUT = 180
_AT_ONCE = 3
_DARK = "--blink-settings=preferredColorScheme=0"
_GOOD = 0.9


def run_audits(url: str, scratch: Path, runs: int) -> tuple[AuditRun, ...]:
    """Check the page `runs` times in light and in dark mode."""
    _lighthouse(["--version"], scratch)  # Downloads it once, before several runs need it.
    jobs = [(mode, number) for number in range(runs) for mode in Mode]
    with ThreadPoolExecutor(_AT_ONCE) as pool:
        return tuple(pool.map(lambda job: _run_audit(url, scratch, *job), jobs))


def _run_audit(url: str, scratch: Path, mode: Mode, number: int) -> AuditRun:
    out = scratch / f"lighthouse-{mode}-{number}.json"
    out.unlink(missing_ok=True)
    flags = "--headless=new" + (f" {_DARK}" if mode is Mode.DARK else "")
    # Lighthouse can fail while it cleans up on Windows, so the report decides, not the exit code.
    error = _lighthouse(
        [
            *(url, "--quiet", f"--chrome-flags={flags}", "--only-categories=accessibility"),
            *("--output=json", f"--output-path={out}"),
        ],
        scratch,
    )
    try:
        report = json.loads(out.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        raise ToolError(f"Lighthouse gave no report: {error}") from exc
    return read_report(report, mode)


def read_report(report: dict, mode: Mode) -> AuditRun:
    category = report.get("categories", {}).get("accessibility") or {}
    if report.get("runtimeError") or category.get("score") is None:
        why = report.get("runtimeError", {}).get("message", "there is no score")
        raise ToolError(f"Lighthouse could not judge the page: {why}")
    failed = {}
    for ref in category["auditRefs"]:
        audit = report["audits"][ref["id"]]
        if ref["weight"] > 0 and audit["score"] is not None and audit["score"] < _GOOD:
            nodes = [i["node"] for i in audit.get("details", {}).get("items", []) if "node" in i]
            places = tuple(_place(node) for node in nodes)
            failed[ref["id"]] = Audit(ref["id"], audit["title"].replace("`", ""), places)
    return AuditRun(mode, round(category["score"] * 100), failed)


def _place(node: dict) -> Place:
    return Place(
        selector=node.get("selector", ""),
        snippet=" ".join(node.get("snippet", "").split()),
        text=" ".join(node.get("nodeLabel", "").split()),
        explanation=node.get("explanation", ""),
    )


def _lighthouse(args: list[str], scratch: Path) -> str:
    npx = shutil.which("npx")
    if npx is None:
        raise ToolError("npx is not installed, it comes with Node.js")
    env = os.environ | {"CHROME_PATH": str(find_browser())}
    # Not started inside the repo, so its npm settings cannot choose another Lighthouse.
    done = run([npx, "--yes", f"lighthouse@{VERSION}", *args], scratch, _TIMEOUT, env)
    lines = [*done.out.strip().splitlines(), *done.err.strip().splitlines()]
    return lines[-1][:300] if lines else f"exit code {done.code}"
