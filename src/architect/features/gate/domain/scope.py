"""G1: does the patch stay within what was planned?"""

from __future__ import annotations

from pathlib import PurePosixPath

from architect.core.verdict import CheckResult, FileChange, Outcome
from architect.features.gate.domain.models import Change
from architect.features.gate.domain.structure import difference_outside, import_changes
from architect.features.scan.data.source_tree import role_of
from architect.features.scan.domain.models import Kind, Role

CODE, NAME = "G1", "Scope"
MAX_LINES = 200

_AUTH = {"auth", "oauth", "authentication", "authorization", "login", "permissions", "crypto"}
_MIGRATIONS = {"migrations", "alembic"}
_CI = {".github", ".gitlab", ".circleci"}
_CI_FILES = {".gitlab-ci.yml", "azure-pipelines.yml", "jenkinsfile", ".travis.yml"}
_CONFIG_FILES = {
    "pyproject.toml", "setup.cfg", "setup.py", "tox.ini", "pytest.ini", ".pytest.ini", "noxfile.py",
    "ruff.toml", ".ruff.toml", ".coveragerc", ".flake8", ".pylintrc", "mypy.ini", "uv.lock",
    "poetry.lock", "pdm.lock", "dockerfile", ".gitattributes", ".gitmodules",
}  # fmt: skip


def check_scope(change: Change) -> CheckResult:
    if not change.files:
        return _result(Outcome.REJECTED, "the patch changes nothing")
    if problems := [p for f in change.files if (p := _file_problem(f, change))]:
        return _result(Outcome.REJECTED, *problems)
    lines = sum(f.added + f.deleted for f in change.files if not is_new_test(f))
    if (unplanned := lines - _planned_removals(change)) > MAX_LINES:
        reason = f"{unplanned} lines changed outside the finding, the limit is {MAX_LINES}"
        return _result(Outcome.REJECTED, reason)
    protected = [f"{f.path} is protected: {why}" for f in change.files if (why := protection(f))]
    if protected:
        return _result(Outcome.NEEDS_DECISION, *protected, final=True)
    if change.finding.kind is Kind.DEAD_CODE and (problems := _beyond_removal(change)):
        return _result(Outcome.REJECTED, *problems)
    return _result(Outcome.PASSED, f"{len(change.files)} files and {lines} lines, all planned")


def is_new_test(file: FileChange) -> bool:
    """Adding tests is welcome. A new conftest.py is not, because it can alter other tests."""
    name = PurePosixPath(file.path).name
    return file.status == "A" and role_of(file.path) is Role.TEST and name.startswith("test_")


def protection(file: FileChange) -> str | None:
    """Why a person has to decide about this file, or None."""
    path = PurePosixPath(file.path.lower())
    folders = set(path.parts[:-1])
    if is_new_test(file):
        return None
    if path.name.startswith(".env"):
        return "environment file"
    if folders & _CI or path.name in _CI_FILES:
        return "CI"
    if path.name in _CONFIG_FILES or path.name.startswith("requirements"):
        return "settings that the checks depend on"
    if folders & _MIGRATIONS:
        return "database migration"
    if (folders | {path.stem}) & _AUTH:
        return "authentication or permissions"
    if role_of(file.path) is Role.TEST:
        return "existing test"
    return None


def _planned_removals(change: Change) -> int:
    """Removed lines that the finding itself points at. Nobody has to search for those."""
    return sum(
        any(p.path == file.path and p.line <= line <= p.end_line for p in change.finding.locations)
        for file in change.files
        for line in file.old_lines
    )


def _file_problem(file: FileChange, change: Change) -> str | None:
    if not file.is_regular:
        return f"{file.path} is a binary file, link or submodule"
    if is_new_test(file) or file.path in change.allowed or protection(file):
        return None
    return f"{file.path} is not part of the plan"


def _beyond_removal(change: Change) -> list[str]:
    """Removing dead code must leave everything around it exactly as it was."""
    problems = []
    for path in change.touched:
        old, new = change.old.trees.get(path), change.new.trees.get(path)
        if old is None or new is None:
            if path not in change.new.unreadable:
                problems.append(f"{path} is added or removed as a whole")
            continue
        places = [p for p in change.finding.locations if p.path == path]
        problems += [f"{path} also changes {what}" for what in difference_outside(old, new, places)]
        added, unrelated = import_changes(old, new, places)
        problems += [f"{path} adds or changes the import of {name}" for name in added]
        problems += [f"{path} drops the import `{name}`, which is still used" for name in unrelated]
    return problems


def _result(outcome: Outcome, *reasons: str, final: bool = False) -> CheckResult:
    return CheckResult(CODE, NAME, outcome, reasons, final=final)
