"""G2: does the code still parse, import and pass basic lint?"""

from __future__ import annotations

import ast
import io
import json
import re
import tokenize
from collections import Counter
from pathlib import Path

from architect.core.process import ToolTimeout
from architect.core.verdict import CheckResult, FileChange, Outcome
from architect.features.gate.data.sandbox import (
    RunDied,
    Sandbox,
    module_name,
    require_local_modules,
)
from architect.features.gate.domain.models import Baseline, Change, Version
from architect.features.gate.domain.scope import is_new_test
from architect.features.gate.domain.structure import names_of
from architect.features.scan.data.lint_tools import run_ruff
from architect.features.scan.domain.models import Kind

CODE, NAME = "G2", "Static"
_SILENCER = re.compile(
    r"#.*\b(noqa|nosec|type:\s*ignore|pragma:\s*no\s*cover|pylint:\s*disable|pyright:\s*ignore)",
    re.I,
)


def check_static(
    change: Change, baseline: Baseline, sandbox: Sandbox, before: Path, after: Path
) -> CheckResult:
    paths = change.touched
    broken = [f"{p}: {why}" for p, why in _unreadable(change).items()]
    silenced = [
        f"{p} adds a comment that silences a checker" for p in paths if _silences(change, p)
    ]
    if problems := broken + silenced or _new_lint_errors(change, before, after):
        return CheckResult(CODE, NAME, Outcome.REJECTED, tuple(problems))
    modules = importable_modules(change.new, baseline)
    old_failures, used = _try_imports(sandbox, before, modules, dead_members(change))
    if used:
        return CheckResult(CODE, NAME, Outcome.REJECTED, tuple(used))
    try:
        new_failures, _ = _try_imports(sandbox, after, modules, [])
    except (RunDied, ToolTimeout) as exc:
        return CheckResult(CODE, NAME, Outcome.REJECTED, (f"imports no longer finish: {exc}",))
    problems = [
        f"`{name}` can no longer be imported: {why}"
        for name, why in new_failures.items()
        if name not in old_failures
    ]
    if problems:
        return CheckResult(CODE, NAME, Outcome.REJECTED, tuple(problems))
    note = f"{len(modules) - len(new_failures)} modules import and no new lint errors"
    if new_failures:
        note += f" ({len(new_failures)} modules already failed to import before the change)"
    return CheckResult(CODE, NAME, Outcome.PASSED, (note,))


def importable_modules(version: Version, baseline: Baseline) -> list[str]:
    """Modules in packages, plus the ones the tests load. Loose scripts could start real work."""
    packages = {p.rsplit("/", 1)[0] for p in version.trees if p.endswith("/__init__.py")}
    found = set()
    for path in version.trees:
        name = module_name(path)
        folders = path.split("/")[:-1]
        if folders and folders[0] == "src":
            folders = folders[1:]
        prefix = "src/" if path.startswith("src/") else ""
        chain = [prefix + "/".join(folders[: n + 1]) for n in range(len(folders))]
        is_packaged = bool(chain) and all(folder in packages for folder in chain)
        if name in baseline.modules or (is_packaged and not name.endswith("__main__")):
            found.add(name)
    return sorted(found)


def _unreadable(change: Change) -> dict[str, str]:
    touched: list[FileChange] = [f for f in change.files if not is_new_test(f)]
    return {
        f.path: change.new.unreadable[f.path] for f in touched if f.path in change.new.unreadable
    }


def _silences(change: Change, path: str) -> bool:
    old, new = change.old.texts.get(path, ""), change.new.texts.get(path, "")
    return _count_silencers(new) > _count_silencers(old)


def _count_silencers(text: str) -> int:
    tokens = tokenize.generate_tokens(io.StringIO(text).readline)
    return sum(t.type == tokenize.COMMENT and bool(_SILENCER.search(t.string)) for t in tokens)


def _new_lint_errors(change: Change, before: Path, after: Path) -> list[str]:
    def errors(root: Path, version: Version) -> Counter[tuple[str, str]]:
        paths = [p for p in change.touched if p in version.trees]
        rows = run_ruff(root, paths, ["--select=E9,F"]) if paths else []
        return Counter((row["path"], f"{row['code']} {row['message']}") for row in rows)

    fresh = errors(after, change.new) - errors(before, change.old)
    return [f"{path}: {message}" for path, message in sorted(fresh)]


def dead_members(change: Change) -> list[tuple[str, str, str]]:
    """Class members that the finding calls dead, as (module, class, name).

    Two things show that such a name is used after all. A parent class has the same name, so
    the parent's own code may read it. Or the class keeps a list of its members, as enums,
    dataclasses and settings classes do. Both only show up once the class exists.
    """
    if change.finding.kind is not Kind.DEAD_CODE:
        return []
    *owner, name = change.finding.symbol.split(".")
    found = []
    for path in {p.path for p in change.finding.locations}:
        definitions = names_of(change.old.trees.get(path)).definitions
        parts = owner
        if change.finding.title == "unused attribute":  # Set in a method, so skip that part.
            while parts and not isinstance(definitions.get(".".join(parts)), ast.ClassDef):
                parts = parts[:-1]
        if isinstance(definitions.get(".".join(parts)), ast.ClassDef):
            found.append((module_name(path), ".".join(parts), name))
    return found


def _try_imports(
    sandbox: Sandbox, workspace: Path, modules: list[str], members: list[tuple[str, str, str]]
) -> tuple[dict[str, str], list[str]]:
    """Return modules that fail to import, and proof that some members are used after all."""
    if not modules:
        return {}, []
    job = {"ARCHITECT_MODULES": json.dumps(modules), "ARCHITECT_MEMBERS": json.dumps(members)}
    done, result = sandbox.run_probe(workspace, ["-m", "architect_imports"], job)
    if result is None:
        lines = done.err.strip().splitlines()
        raise RunDied(f"importing the modules stopped early: {lines[-1] if lines else done.code}")
    paths = [name.replace(".", "/") + ".py" for name in modules]
    require_local_modules(result["modules"], paths, workspace)
    return result["failed"], result["used"]
