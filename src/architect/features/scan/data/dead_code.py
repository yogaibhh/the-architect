"""Find unreferenced names with vulture and judge each one."""

from __future__ import annotations

from vulture import Vulture

from architect.features.scan.data.source_tree import SourceTree
from architect.features.scan.domain.dead_code import ClassIndex, Unreferenced, judge
from architect.features.scan.domain.models import Finding, Role
from architect.features.scan.domain.usage import UsageIndex


def find_dead_code(tree: SourceTree, *, is_app: bool) -> list[Finding]:
    """Uses in tests and docs count as uses. Only source files are reported."""
    usage = build_usage_index(tree)
    classes = ClassIndex(f.tree for f in tree.python)
    source = {f.path: f for f in tree.with_role(Role.SOURCE)}
    judged = (
        judge(item, source[item.path].tree, usage, classes, is_app=is_app)
        for item in _unreferenced(tree)
        if item.path in source
    )
    return [finding for finding in judged if finding]


def build_usage_index(tree: SourceTree) -> UsageIndex:
    usage = UsageIndex()
    for file in tree.python:
        usage.add_python(file.path, file.tree)
    for text in tree.texts:
        usage.add_text(text.path, text.text, text.is_doc)
    return usage


def _unreferenced(tree: SourceTree) -> list[Unreferenced]:
    if not tree.python:
        return []
    engine = Vulture()
    engine.scavenge([tree.root / f.path for f in tree.python])
    return [
        Unreferenced(
            path=item.filename.resolve().relative_to(tree.root).as_posix(),
            name=item.name,
            type=item.typ,
            line=item.first_lineno,
            end_line=item.last_lineno,
            confidence=item.confidence,
        )
        for item in engine.get_unused_code()
    ]
