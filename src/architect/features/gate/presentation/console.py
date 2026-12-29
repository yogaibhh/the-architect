"""Show a judgement in the terminal."""

from __future__ import annotations

from rich.console import Console
from rich.markup import escape

from architect.features.gate.domain.models import Judgement, Outcome, Status
from architect.features.scan.domain.models import Finding

CHECKS = ("Scope", "Static", "Tests", "Public names", "Behaviour", "Goal")
_OUTCOMES = {
    Outcome.PASSED: ("green", "passed"),
    Outcome.REJECTED: ("red", "rejected"),
    Outcome.NEEDS_DECISION: ("yellow", "needs a decision"),
    Outcome.NOT_NEEDED: ("dim", "not needed"),
}
_STATUSES = {
    Status.ACCEPTED: ("green", "Accepted", "Every check passed."),
    Status.REJECTED: ("red", "Rejected", "There is a problem with this change."),
    Status.NEEDS_DECISION: (
        "yellow",
        "Needs a decision",
        "No fault found, but a person must decide.",
    ),
    Status.NOT_FINISHED: (
        "cyan",
        "Not finished",
        "Something got in the way. This says nothing about the change itself.",
    ),
}


def show(judgement: Judgement, finding: Finding, console: Console) -> None:
    console.print(f"\n[bold]{escape(finding.symbol)}[/]  {finding.title}\n", soft_wrap=True)
    for check in judgement.checks:
        color, label = _OUTCOMES[check.outcome]
        console.print(f"{check.code}  {check.name:<13} [{color}]{label}[/]")
        for reason in check.reasons:
            console.print(f"      {escape(reason)}", soft_wrap=True, style="dim")
    for index in range(len(judgement.checks), len(CHECKS)):
        console.print(f"G{index + 1}  {CHECKS[index]:<13} [dim]did not run[/]")
    color, label, meaning = _STATUSES[judgement.status]
    console.print(f"\n[bold {color}]{label}.[/] {meaning}")
    if judgement.problem:
        console.print(escape(judgement.problem), soft_wrap=True)
    console.print("Your repo was not changed.")
