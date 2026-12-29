"""Run the scanned repo's own code with a clean environment.

This is a fence, not a sandbox: the code can still read files this user can read. Only judge
repos you would also run by hand.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from architect.core.process import Completed, ToolError, run
from architect.features.gate.data.workspace import RepoNotReady


class RunDied(ToolError):
    """Python ended before the probe could write its result."""


PROBES = Path(__file__).resolve().parent.parent / "probe"
_PASSED_ON = ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "LANG", "LC_ALL")
_PASSED_ON += ("NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")


@dataclass(frozen=True)
class Sandbox:
    python: Path
    scratch: Path
    """A private folder for home, temporary files and results."""
    timeout: float

    def run(
        self, workspace: Path, args: list[str], extra: dict[str, str], timeout: float | None = None
    ) -> Completed:
        command = [str(self.python), *args]
        return run(command, workspace, timeout or self.timeout, self.environment(workspace) | extra)

    def run_probe(
        self, workspace: Path, args: list[str], extra: dict[str, str], timeout: float | None = None
    ) -> tuple[Completed, dict | None]:
        """Run one of our probes and read the result file it leaves behind, if any."""
        out = self.scratch / "result.json"
        out.unlink(missing_ok=True)
        done = self.run(workspace, args, {"ARCHITECT_OUT": str(out), **extra}, timeout)
        try:
            return done, json.loads(out.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return done, None

    def environment(self, workspace: Path) -> dict[str, str]:
        """Only harmless variables. Tokens and passwords of this user are left out."""
        home, temp = self.scratch / "home", self.scratch / "tmp"
        home.mkdir(exist_ok=True)
        temp.mkdir(exist_ok=True)
        env = {name: os.environ[name] for name in _PASSED_ON if name in os.environ}
        env |= dict.fromkeys(("TEMP", "TMP", "TMPDIR"), str(temp))
        env |= dict.fromkeys(("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"), str(home))
        env |= {
            "PYTHONPATH": os.pathsep.join(str(p) for p in [PROBES, *import_roots(workspace)]),
            "PYTHONHASHSEED": "0",
            "PYTHONDONTWRITEBYTECODE": "1",
            "ARCHITECT_ROOT": str(workspace),
        }
        return env


def find_python(repo: Path, given: Path | None) -> Path:
    """The interpreter that has the repo's dependencies and pytest installed."""
    choices = [given] if given else [repo / ".venv/Scripts/python.exe", repo / ".venv/bin/python"]
    for choice in choices:
        if choice.is_file():
            return choice.absolute()
    if given:
        raise RepoNotReady(f"there is no Python at {given}")
    raise RepoNotReady(
        "no .venv found in the repo, use --python to say which Python runs its tests"
    )


def check_python(sandbox: Sandbox, workspace: Path) -> list[str]:
    """Make sure tests can run at all. Return extra pytest options this Python needs."""
    code = (
        "import sys; print(sys.version_info >= (3, 12)); import pytest; "
        "from importlib.util import find_spec as f; print(bool(f('xdist')), bool(f('pytest_cov')))"
    )
    done = sandbox.run(workspace, ["-c", code], {}, timeout=60)
    if done.code == 0 and done.out.startswith("True"):
        # The probe can only watch tests in its own process, and not next to a second recorder.
        *_, has_xdist, has_cov = done.out.split()
        return ["-n0"] * (has_xdist == "True") + ["--no-cov"] * (has_cov == "True")
    if done.out.startswith("False"):
        raise RepoNotReady("the gate needs the repo's tests to run on Python 3.12 or newer")
    raise RepoNotReady(f"pytest does not work in {sandbox.python}")


def import_roots(workspace: Path) -> list[Path]:
    src = workspace / "src"
    return [src, workspace] if src.is_dir() else [workspace]


def module_name(path: str) -> str:
    parts = path.removesuffix(".py").split("/")
    if parts[0] == "src" and len(parts) > 1:
        parts = parts[1:]
    return ".".join(parts[:-1] if parts[-1] == "__init__" and len(parts) > 1 else parts)


def require_local_modules(modules: dict[str, str], paths: list[str], workspace: Path) -> None:
    """Stop when the code under test was loaded from an installed copy instead of our clone."""
    ours = {module_name(p).split(".")[0] for p in paths} - {"setup", "tests", "__main__"}
    for name in sorted(ours & set(modules)):
        if not Path(modules[name]).resolve().is_relative_to(workspace):
            raise ToolError(
                f"`{name}` was loaded from {modules[name]}, not from the code under test"
            )
