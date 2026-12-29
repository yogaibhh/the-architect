"""Read-only Git queries."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from architect.core.process import ToolError, run_tool

# A repository's own config can name a program for Git to run. Turn that off.
SAFE_GIT = (
    "git",
    "--no-optional-locks",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.quotePath=false",
)


@dataclass(frozen=True)
class GitState:
    commit: str | None
    dirty: bool


def git_state(root: Path) -> GitState | None:
    """Return the commit and cleanliness of `root`, or None outside a Git repository."""
    try:
        run_tool([*SAFE_GIT, "rev-parse", "--git-dir"], cwd=root)
    except ToolError:
        return None
    try:
        commit = run_tool([*SAFE_GIT, "rev-parse", "--verify", "HEAD"], cwd=root).strip()
    except ToolError:
        commit = None
    status = run_tool([*SAFE_GIT, "status", "--porcelain", "--", "."], cwd=root)
    return GitState(commit=commit, dirty=bool(status.strip()))


def git_files(root: Path) -> list[str]:
    """List tracked and new files under `root`, leaving out ignored ones."""
    out = run_tool(
        [*SAFE_GIT, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "."],
        cwd=root,
    )
    return sorted({name for name in out.split("\0") if name})
