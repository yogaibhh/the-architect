"""Find copied blocks of lines across files, using pylint's similarity engine.

The engine is called directly instead of through the pylint command, because the command
would read the scanned repository's own pylint settings, and those can run code.
"""

from __future__ import annotations

import io

from pylint.checkers.symilar import Symilar

from architect.features.scan.data.source_tree import PythonFile
from architect.features.scan.domain.models import Finding, Kind, Location, Verdict

MIN_LINES = 8


def find_duplicate_blocks(files: list[PythonFile], known: list[Finding]) -> list[Finding]:
    """Return copied blocks that are not already covered by a duplicated function."""
    engine = Symilar(
        min_lines=MIN_LINES,
        ignore_comments=True,
        ignore_docstrings=True,
        ignore_imports=True,
        ignore_signatures=True,
    )
    for file in files:
        engine.append_stream(file.path, io.StringIO(file.text))
    findings = []
    for count, chunks in engine._compute_sims():
        # The engine counts lines from 0 and its end is exclusive.
        places = sorted(Location(lines.name, start + 1, end) for lines, start, end in chunks)
        if not _is_covered(places, known):
            findings.append(_finding(count, tuple(places)))
    return findings


def _is_covered(places: list[Location], known: list[Finding]) -> bool:
    return any(all(any(_mostly_in(p, k) for k in f.locations) for p in places) for f in known)


def _mostly_in(part: Location, whole: Location) -> bool:
    shared = min(part.end_line, whole.end_line) - max(part.line, whole.line) + 1
    return part.path == whole.path and shared >= 0.5 * (part.end_line - part.line + 1)


def _finding(count: int, places: tuple[Location, ...]) -> Finding:
    return Finding(
        kind=Kind.DUPLICATE,
        verdict=Verdict.REVIEW,
        title="copied block of lines",
        symbol=" = ".join(dict.fromkeys(p.path for p in places)),
        locations=places,
        proofs=(f"{count} lines of code are the same",),
        doubts=("compared as text only, so the surrounding code may give it another meaning",),
    )
