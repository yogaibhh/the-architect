"""Show a judgement in the terminal."""

from __future__ import annotations

from collections.abc import Sequence

from rich.console import Console
from rich.markup import escape

from architect.core.verdict import Judgement, Outcome, Status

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


def show(
    judgement: Judgement, title: str, letter: str, names: Sequence[str], console: Console
) -> None:
    """`letter` and `names` list all checks of this gate, so the ones that did not run show too."""
    console.print(f"\n{title}\n", soft_wrap=True)
    for check in judgement.checks:
        color, label = _OUTCOMES[check.outcome]
        console.print(f"{check.code}  {check.name:<13} [{color}]{label}[/]")
        for reason in check.reasons:
            console.print(f"      {escape(reason)}", soft_wrap=True, style="dim")
    for index in range(len(judgement.checks), len(names)):
        console.print(f"{letter}{index + 1}  {names[index]:<13} [dim]did not run[/]")
    color, label, meaning = _STATUSES[judgement.status]
    console.print(f"\n[bold {color}]{label}.[/] {meaning}")
    if judgement.problem:
        console.print(escape(judgement.problem), soft_wrap=True)
    console.print("Your repo was not changed.")
