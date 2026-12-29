"""Show the findings of a web app in the terminal."""

from __future__ import annotations

from collections.abc import Sequence

from rich.console import Console
from rich.markup import escape

from architect.features.web.domain.audits import NAMING, SUPPORTED
from architect.features.web.domain.models import WebFinding

CHECKS = ("Scope", "Static", "Tests", "Page content", "Goal", "Design", "In use")


def show_findings(findings: Sequence[WebFinding], commit: str, console: Console) -> None:
    if not findings:
        console.print(f"\nNo accessibility problems on the start page of {commit[:10]}.")
        console.print("Lighthouse finds only part of them, so this is not proof.", style="dim")
        return
    console.print(f"\n[bold]{len(findings)} accessibility problems[/] at {commit[:10]}\n")
    for finding in findings:
        modes = " and ".join(finding.modes)
        console.print(f"[bold]{finding.id}[/]  {escape(finding.title)}", soft_wrap=True)
        console.print(f"  in {modes} mode, {_best(finding)}", style="dim")
        for place in finding.places[:3]:
            console.print(f"  {escape(place.snippet[:160])}", soft_wrap=True)
        if len(finding.places) > 3:
            console.print(f"  and {len(finding.places) - 3} more", style="dim")
        console.print()


def _best(finding: WebFinding) -> str:
    if finding.id not in SUPPORTED:
        return "the gate cannot judge a fix for this yet"
    if finding.id in NAMING:
        return "a person has to confirm the fix"
    return "the gate can prove a fix"
