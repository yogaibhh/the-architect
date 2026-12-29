"""W1: does the patch stay small and inside the app's own source?"""

from __future__ import annotations

from pathlib import PurePosixPath

from architect.core.verdict import CheckResult, FileChange, Outcome
from architect.features.web.domain.models import WebChange

CODE, NAME = "W1", "Scope"
MAX_FILES = 3
MAX_LINES = 40

SOURCE = {".tsx", ".jsx", ".ts", ".js", ".mjs", ".css", ".scss", ".less", ".vue", ".svelte", ".html"}
COMPONENTS = SOURCE - {".css", ".scss", ".less", ".html"}
_TEST_FOLDERS = {"test", "tests", "__tests__", "__mocks__", "e2e", "cypress"}


def check_scope(change: WebChange) -> CheckResult:
    if not change.files:
        return _result(Outcome.REJECTED, "the patch changes nothing")
    if problems := [p for f in change.files if (p := _problem(f))]:
        return _result(Outcome.REJECTED, *problems)
    if len(change.files) > MAX_FILES:
        reason = f"{len(change.files)} files changed, the limit is {MAX_FILES}"
        return _result(Outcome.REJECTED, reason)
    if (count := len(change.lines)) > MAX_LINES:
        return _result(Outcome.REJECTED, f"{count} lines changed, the limit is {MAX_LINES}")
    if protected := [f.path for f in change.files if not is_open(f.path)]:
        reasons = [f"{path} is protected, a person has to decide about it" for path in protected]
        return CheckResult(CODE, NAME, Outcome.NEEDS_DECISION, tuple(reasons), final=True)
    return _result(Outcome.PASSED, f"{len(change.files)} files and {count} lines")


def is_open(path: str) -> bool:
    """May a patch change this file without a person?"""
    parts = PurePosixPath(path.lower())
    if path == "index.html":
        return True
    is_test = ".test." in parts.name or ".spec." in parts.name or set(parts.parts) & _TEST_FOLDERS
    return parts.parts[0] == "src" and parts.suffix in SOURCE and not is_test


def touches_components(change: WebChange) -> bool:
    return any(PurePosixPath(f.path).suffix.lower() in COMPONENTS for f in change.files)


def _problem(file: FileChange) -> str | None:
    if not file.is_regular:
        return f"{file.path} is a binary file, link or submodule"
    if file.status == "D":
        return f"{file.path} is deleted, a fix should not need that"
    if file.status == "A" and is_open(file.path):
        return f"{file.path} is a new file, a fix should not need that"
    return None


def _result(outcome: Outcome, *reasons: str) -> CheckResult:
    return CheckResult(CODE, NAME, outcome, reasons)
