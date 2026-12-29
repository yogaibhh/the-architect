"""Command line entry point."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.markup import escape

from architect import __version__
from architect.core.process import ToolError
from architect.core.run_log import default_log, record
from architect.core.verdict import Judgement, Status
from architect.core.verdict_console import show as show_judgement
from architect.core.workspace import temporary_folder
from architect.features.gate.presentation.console import CHECKS as CODE_CHECKS
from architect.features.gate.service import GateOptions, prepare
from architect.features.scan.presentation.console import show
from architect.features.scan.presentation.files import write_report
from architect.features.scan.service import scan
from architect.features.web import service as web
from architect.features.web.presentation.console import CHECKS as WEB_CHECKS
from architect.features.web.presentation.console import show_findings

EXIT_CODES = {
    Status.ACCEPTED: 0,
    Status.REJECTED: 1,
    Status.NEEDS_DECISION: 3,
    Status.NOT_FINISHED: 4,
}


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = _parser().parse_args(argv)
    try:
        return args.run(args)
    except (OSError, ToolError, LookupError) as exc:
        text = exc.args[0] if isinstance(exc, LookupError) and exc.args else exc
        print(f"architect: {text}", file=sys.stderr)
        return 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="architect", description="AI proposes refactors, measurements decide."
    )
    parser.add_argument("--version", action="version", version=f"architect {__version__}")
    commands = parser.add_subparsers(required=True, metavar="command")

    command = commands.add_parser(
        "scan", help="find dead code, duplicates and risks, change nothing"
    )
    command.add_argument("repo", type=Path, help="folder to scan")
    command.add_argument(
        "--app",
        action="store_true",
        help="the repo is an application, so nothing outside it uses its public names",
    )
    command.add_argument(
        "--out", type=Path, help="folder for the report (default: ~/.architect/reports)"
    )
    _add_web_options(command)
    command.set_defaults(run=_scan)

    command = commands.add_parser("gate", help="judge a patch, change nothing")
    command.add_argument("repo", type=Path, help="Git repo without uncommitted changes")
    command.add_argument("--patch", type=Path, required=True, help="patch made with git diff")
    command.add_argument("--finding", required=True, help="id from the scan report it should fix")
    command.add_argument("--app", action="store_true", help="same meaning as for scan")
    command.add_argument(
        "--allow", action="append", default=[], metavar="FILE", help="another file it may change"
    )
    command.add_argument(
        "--accept-doubts",
        action="store_true",
        help="you read the doubts in the scan report and want the change anyway",
    )
    command.add_argument("--python", type=Path, help="Python that runs the repo's tests")
    command.add_argument("--tests", action="append", default=[], help="extra pytest argument")
    command.add_argument("--runs", type=int, default=3, help="test runs before the change")
    command.add_argument("--timeout", type=float, default=600, help="seconds allowed per test run")
    _add_web_options(command)
    command.set_defaults(run=_gate)
    return parser


def _add_web_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--web", action="store_true", help="look at the accessibility of a web app instead"
    )
    command.add_argument(
        "--dist", default="dist", help="with --web: folder that npm run build writes to"
    )


def _scan(args: argparse.Namespace) -> int:
    root = args.repo.resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"{root} is not a folder")
    out = (args.out or _default_folder(root)).resolve()
    if args.web:
        return _scan_web(root, args)
    if out.is_relative_to(root):
        raise OSError("scan never writes into the scanned repo, choose another --out folder")
    report = scan(root, is_app=args.app)
    markdown, _ = write_report(report, out)
    show(report, Console(highlight=False), markdown)
    return 0


def _gate(args: argparse.Namespace) -> int:
    if not args.patch.is_file():
        raise FileNotFoundError(f"there is no patch at {args.patch}")
    if args.web:
        return _gate_web(args)
    options = GateOptions(
        is_app=args.app,
        python=args.python,
        tests=tuple(args.tests),
        baseline_runs=max(1, args.runs),
        timeout=args.timeout,
    )
    console = Console(highlight=False)
    with temporary_folder() as folder:
        with console.status("Measuring the code as it is now"):
            gate = prepare(args.repo, folder, options)
            finding = gate.finding(args.finding)
        with console.status("Judging the patch"):
            judgement: Judgement = gate.judge(
                args.patch, finding, also_allowed=args.allow, doubts_accepted=args.accept_doubts
            )
    record(default_log(), args.repo.resolve(), gate.commit, finding, args.patch, judgement)
    title = f"[bold]{escape(finding.symbol)}[/]  {finding.title}"
    show_judgement(judgement, title, "G", CODE_CHECKS, console)
    return EXIT_CODES[judgement.status]


def _scan_web(root: Path, args: argparse.Namespace) -> int:
    console = Console(highlight=False)
    with temporary_folder() as folder, console.status("Building the app and looking at it"):
        commit, findings = web.scan(root, folder, web.WebOptions(output=args.dist, runs=1))
    show_findings(findings, commit, console)
    return 0


def _gate_web(args: argparse.Namespace) -> int:
    options = web.WebOptions(output=args.dist, runs=max(1, args.runs), timeout=args.timeout)
    console = Console(highlight=False)
    with temporary_folder() as folder:
        with console.status("Measuring the app as it is now"):
            gate = web.prepare(args.repo, folder, options)
            finding = gate.finding(args.finding)
        with console.status("Judging the patch"):
            judgement = gate.judge(args.patch, finding)
    record(default_log(), args.repo.resolve(), gate.commit, finding, args.patch, judgement)
    title = f"[bold]{finding.id}[/]  {escape(finding.title)}"
    show_judgement(judgement, title, "W", WEB_CHECKS, console)
    return EXIT_CODES[judgement.status]


def _default_folder(root: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return Path.home() / ".architect" / "reports" / root.name / stamp
