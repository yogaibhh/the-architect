"""Show a scan summary in the terminal."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from architect.features.scan.domain.models import Finding, Kind, ScanReport, Verdict
from architect.features.scan.presentation.files import HEADINGS

_SHOWN = 10


def show(report: ScanReport, console: Console, saved_to: Path) -> None:
    name = escape(Path(report.root).name)
    console.print(f"\n[bold]{name}[/]  {report.source_files} files, {report.source_lines} lines")
    if report.dirty:
        console.print(
            "[yellow]This repo has uncommitted changes, so results may not match its commit.[/]"
        )
    console.print(_table(report))
    for skipped in report.skipped:
        console.print(f"[red]Not checked:[/] {escape(skipped.what)} ({escape(skipped.reason)})")
    candidates = [f for f in report.findings if f.verdict is Verdict.CANDIDATE]
    if candidates:
        console.print("\n[bold]Candidates[/]")
        for finding in candidates[:_SHOWN]:
            console.print(_line(finding), soft_wrap=True)
        if len(candidates) > _SHOWN:
            console.print(f"  and {len(candidates) - _SHOWN} more in the report")
    console.print("\nNothing in the scanned repo was changed.")
    console.print(f"Report: {escape(str(saved_to))}", soft_wrap=True)


def _table(report: ScanReport) -> Table:
    table = Table(box=None, padding=(0, 3, 0, 0), header_style="dim")
    table.add_column("Check")
    for title in ("Candidate", "Needs review", "Report only"):
        table.add_column(title, justify="right")
    for kind, heading in HEADINGS.items():
        table.add_row(heading, *_cells(report, kind))
    return table


def _cells(report: ScanReport, kind: Kind) -> list[str]:
    styles = {Verdict.CANDIDATE: "green", Verdict.REVIEW: "yellow", Verdict.REPORT_ONLY: "cyan"}
    counts = {v: len(report.of(kind, v)) for v in Verdict}
    return [f"[{styles[v]}]{n}[/]" if n else "[dim]0[/]" for v, n in counts.items()]


def _line(finding: Finding) -> str:
    places = ", ".join(str(loc) for loc in finding.locations)
    return f"  [green]{escape(finding.symbol)}[/]  {finding.title}  [dim]{escape(places)}[/]"
