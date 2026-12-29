"""Read the Python side of a workspace."""

from __future__ import annotations

from pathlib import Path

from architect.features.gate.domain.models import Version
from architect.features.scan.data.source_tree import load_tree
from architect.features.scan.domain.models import Role


def read_version(workspace: Path) -> Version:
    """Read the Python files that count as source."""
    tree = load_tree(workspace)
    source = tree.with_role(Role.SOURCE)
    return Version(
        texts={f.path: f.text for f in source},
        trees={f.path: f.tree for f in source},
        unreadable={s.what: s.reason for s in tree.skipped},
    )
