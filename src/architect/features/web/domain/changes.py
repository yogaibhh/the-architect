"""Read the lines of a patch."""

from __future__ import annotations

import re

from architect.features.web.domain.models import Line

_FILE = re.compile(r"^diff --git a/(.+) b/\1$")


def read_lines(diff: str) -> tuple[Line, ...]:
    lines, path, in_change = [], "", False
    for row in diff.splitlines():
        if match := _FILE.match(row):
            path, in_change = match[1], False
        elif row.startswith("@@"):
            in_change = True
        elif in_change and row[:1] in ("+", "-") and row[1:].strip():
            lines.append(Line(path, row[0] == "+", row[1:]))
    return tuple(lines)
