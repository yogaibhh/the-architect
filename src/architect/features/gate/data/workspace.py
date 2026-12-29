"""Clean copies of the repo: one before the change, one after. The original is never touched."""

from __future__ import annotations

import os
import re
import shutil
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from architect.core.git import SAFE_GIT, git_state
from architect.core.process import ToolError, run, run_tool
from architect.features.gate.domain.models import FileChange, Version
from architect.features.scan.data.source_tree import load_tree
from architect.features.scan.domain.models import Role

_REGULAR = {"100644", "100755", "000000"}
_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+")


class PatchError(ValueError):
    """The patch itself is unusable."""


class RepoNotReady(ToolError):
    """The repo cannot be judged in its current state."""


@contextmanager
def temporary_folder() -> Iterator[Path]:
    folder = Path(tempfile.mkdtemp(prefix="architect-")).resolve()
    try:
        yield folder
    finally:
        shutil.rmtree(folder, onexc=_make_writable)


def clean_commit(repo: Path) -> str:
    """Return the commit to work from. Refuse a repo with changes that are not committed."""
    state = git_state(repo)
    if state is None or state.commit is None:
        raise RepoNotReady("the gate needs a Git repo with at least one commit")
    if state.dirty:
        raise RepoNotReady("this repo has uncommitted changes, commit or stash them first")
    return state.commit


def clone(repo: Path, commit: str, target: Path) -> Path:
    """Copy only committed files, so .env and other local files stay behind."""
    run_tool(
        [
            *(*SAFE_GIT, "-c", "core.autocrlf=false", "-c", "core.symlinks=false"),
            *("clone", "--quiet", "--no-checkout", "--no-tags", "--", str(repo), str(target)),
        ],
        cwd=target.parent,
    )
    for key, value in (("core.autocrlf", "false"), ("core.symlinks", "false")):
        run_tool([*SAFE_GIT, "config", key, value], cwd=target)
    run_tool([*SAFE_GIT, "checkout", "--quiet", "--detach", commit], cwd=target)
    return target


def apply_patch(workspace: Path, patch: Path) -> tuple[FileChange, ...]:
    """Apply a patch to a clone and describe every file it touches."""
    done = run([*SAFE_GIT, "apply", "--index", "--whitespace=nowarn", str(patch)], cwd=workspace)
    if done.code != 0:
        first = (done.err.strip().splitlines() or ["unknown reason"])[0]
        raise PatchError(f"the patch does not apply: {first.removeprefix('error: ')}")
    return read_changes(workspace)


def read_changes(workspace: Path) -> tuple[FileChange, ...]:
    diff = [*SAFE_GIT, "diff", "--cached", "--no-renames", "--no-ext-diff", "--no-textconv"]
    raw = run_tool([*diff, "--raw", "-z"], cwd=workspace).split("\0")
    counts = _numstat(run_tool([*diff, "--numstat", "-z"], cwd=workspace))
    changes = []
    for header, path in zip(raw[0::2], raw[1::2], strict=False):
        old_mode, new_mode, _, _, status = header.lstrip(":").split(" ")
        added, deleted = counts[path]
        body = run_tool([*diff, "--unified=0", "--", path], cwd=workspace)
        changes.append(
            FileChange(
                path=path,
                status=status[0],
                added=added,
                deleted=deleted,
                is_regular={old_mode, new_mode} <= _REGULAR and added >= 0,
                old_lines=_old_lines(body),
            )
        )
    return tuple(changes)


def read_version(workspace: Path) -> Version:
    """Read the Python files that count as source."""
    tree = load_tree(workspace)
    source = tree.with_role(Role.SOURCE)
    return Version(
        texts={f.path: f.text for f in source},
        trees={f.path: f.tree for f in source},
        unreadable={s.what: s.reason for s in tree.skipped},
    )


def _numstat(text: str) -> dict[str, tuple[int, int]]:
    counts = {}
    for row in filter(None, text.split("\0")):
        added, deleted, path = row.split("\t", 2)
        # Git prints "-" for binary files.
        counts[path] = (-1, -1) if added == "-" else (int(added), int(deleted))
    return counts


def _old_lines(diff: str) -> frozenset[int]:
    found: set[int] = set()
    for line in diff.splitlines():
        if match := _HUNK.match(line):
            start, count = int(match[1]), int(match[2] or 1)
            found.update(range(start, start + count))
    return frozenset(found)


def _make_writable(function, path, _error) -> None:
    """Git marks its object files read-only, which blocks deletion on Windows."""
    os.chmod(path, stat.S_IWRITE)
    function(path)
