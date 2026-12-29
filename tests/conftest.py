from __future__ import annotations

import textwrap
from collections.abc import Callable, Iterable
from pathlib import Path

import pytest

from architect.features.scan.data.dead_code import find_dead_code
from architect.features.scan.data.source_tree import SourceTree, load_tree
from architect.features.scan.domain.models import Finding, Role
from architect.features.scan.service import find_duplicates


@pytest.fixture
def repo(tmp_path: Path) -> Callable[..., Path]:
    """Write files given as {path: text} into a new folder."""

    def write(files: dict[str, str]) -> Path:
        root = tmp_path / "repo"
        for name, text in files.items():
            file = root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8", newline="\n")
        return root

    return write


@pytest.fixture
def dead_code(repo) -> Callable[..., list[Finding]]:
    def run(files: dict[str, str], *, is_app: bool = True) -> list[Finding]:
        return find_dead_code(_load(repo(files)), is_app=is_app)

    return run


@pytest.fixture
def duplicates(repo) -> Callable[..., list[Finding]]:
    def run(files: dict[str, str]) -> list[Finding]:
        return find_duplicates(_load(repo(files)).with_role(Role.SOURCE))

    return run


def find(findings: Iterable[Finding], symbol: str) -> Finding:
    findings = list(findings)
    matches = [f for f in findings if f.symbol == symbol]
    assert len(matches) == 1, f"{symbol}: {[f.symbol for f in findings]}"
    return matches[0]


def _load(root: Path) -> SourceTree:
    tree = load_tree(root)
    assert tree.skipped == ()
    return tree
