"""Run every check and collect the results into one report."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from architect.features.scan.data.dead_code import find_dead_code
from architect.features.scan.data.duplicate_blocks import find_duplicate_blocks
from architect.features.scan.data.lint_tools import find_complex_functions, find_security_issues
from architect.features.scan.data.source_tree import PythonFile, load_tree
from architect.features.scan.domain.clones import find_clones
from architect.features.scan.domain.models import Finding, Kind, Role, ScanReport, Skipped, Verdict

_KINDS = list(Kind)
_VERDICTS = list(Verdict)


def scan(root: Path, *, is_app: bool = False, kinds: Collection[Kind] = tuple(Kind)) -> ScanReport:
    """Scan `root` without changing it or running any of its code."""
    tree = load_tree(root)
    source = tree.with_role(Role.SOURCE)
    checks: dict[Kind, Callable[[], list[Finding]]] = {
        Kind.DEAD_CODE: lambda: find_dead_code(tree, is_app=is_app),
        Kind.DUPLICATE: lambda: find_duplicates(source),
        Kind.COMPLEXITY: lambda: find_complex_functions(tree.root, source),
        Kind.SECURITY: lambda: find_security_issues(tree.root, source),
    }
    findings: list[Finding] = []
    skipped = list(tree.skipped)
    with ThreadPoolExecutor(max_workers=len(checks)) as pool:
        running = {kind: pool.submit(checks[kind]) for kind in kinds}
        for kind, future in running.items():
            try:
                findings += future.result()
            except Exception as exc:
                # A crashed check must be visible, not look like "nothing found".
                skipped.append(Skipped(f"{kind} check", f"{type(exc).__name__}: {exc}"))
    return ScanReport(
        root=str(tree.root),
        commit=tree.git.commit if tree.git else None,
        dirty=bool(tree.git and tree.git.dirty),
        source_files=len(source),
        source_lines=sum(f.line_count for f in source),
        test_files=len(tree.with_role(Role.TEST)),
        findings=_number_repeats(sorted(findings, key=_order)),
        skipped=tuple(skipped),
        options={"app": is_app},
    )


def find_duplicates(source: list[PythonFile]) -> list[Finding]:
    functions = find_clones((f.path, f.tree) for f in source)
    return functions + find_duplicate_blocks(source, functions)


def _number_repeats(findings: list[Finding]) -> tuple[Finding, ...]:
    """Give findings that share a name and file their own number, so every id is unique."""
    seen: Counter[str] = Counter()
    numbered = []
    for finding in findings:
        seen[finding.id] += 1
        numbered.append(replace(finding, occurrence=seen[finding.id]))
    return tuple(numbered)


def _order(finding: Finding) -> tuple:
    return (
        _KINDS.index(finding.kind),
        _VERDICTS.index(finding.verdict),
        len(finding.doubts),
        finding.locations,
        finding.symbol,
    )
