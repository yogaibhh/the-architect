"""Install, build, lint and test the app with its own scripts."""

from __future__ import annotations

import json
import os
import shutil
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from architect.core.clean_env import clean_environment
from architect.core.process import Completed, ToolError, ToolTimeout, run
from architect.core.workspace import RepoNotReady
from architect.features.web.domain.models import TestReport

_RUNNERS = {"vitest": ["run", "--reporter=json"], "jest": ["--ci", "--json"]}


@dataclass(frozen=True)
class NodeApp:
    """Runs the repo's code without this user's tokens. This is a fence, not a sandbox."""

    scratch: Path
    timeout: float
    output: str = "dist"
    """The folder that the build script writes to."""

    def install(self, workspace: Path) -> None:
        if not (workspace / "package.json").is_file():
            raise RepoNotReady("there is no package.json, so this is not a web app the gate knows")
        if not (workspace / "package-lock.json").is_file():
            raise RepoNotReady("there is no package-lock.json, only npm is supported for now")
        done = self._npm(workspace, "ci", "--no-audit", "--no-fund", "--prefer-offline")
        if done.code != 0:
            raise RepoNotReady(f"npm ci failed: {_last_words(done)}")

    def build(self, workspace: Path) -> str | None:
        """Return why the build fails, or None when it works."""
        folder = workspace / self.output
        shutil.rmtree(folder, ignore_errors=True)
        done = self._npm(workspace, "run", "build")
        if done.code != 0:
            return _last_words(done)
        if not (folder / "index.html").is_file():
            return f"there is no {self.output}/index.html after the build"
        return None

    def lint(self, workspace: Path) -> tuple[bool | None, str]:
        if "lint" not in _scripts(workspace):
            return None, ""
        done = self._npm(workspace, "run", "lint")
        return done.code == 0, _last_words(done)

    def test(self, workspace: Path) -> TestReport:
        script = _scripts(workspace).get("test")
        if script is None:
            return TestReport(None, "the app has no tests")
        runner = next((name for name in _RUNNERS if name in script), None)
        if runner is None:
            return TestReport(None, f"the gate cannot read the results of `{script}`")
        out = self.scratch / "tests.json"
        out.unlink(missing_ok=True)
        args = ["exec", "--no", "--", runner, *_RUNNERS[runner], f"--outputFile={out}"]
        done = self._npm(workspace, *args)
        try:
            return TestReport(read_outcomes(json.loads(out.read_text("utf-8")), workspace))
        except (FileNotFoundError, json.JSONDecodeError):
            return TestReport(None, f"{runner} left no results: {_last_words(done)}")

    def _npm(self, workspace: Path, *args: str) -> Completed:
        npm = shutil.which("npm")
        if npm is None:
            raise ToolError("npm is not installed, it comes with Node.js")
        env = clean_environment(self.scratch)
        env |= {"CI": "1", "NO_COLOR": "1", "npm_config_update_notifier": "false"}
        if cache := _npm_cache():
            env["npm_config_cache"] = str(cache)
        try:
            return run([npm, *args], workspace, self.timeout, env)
        except ToolTimeout as exc:
            raise ToolTimeout(f"npm {args[0]} {args[-1]} took too long") from exc


def share_packages(source: Path, target: Path) -> None:
    """Let a second copy of the app use the packages that are already installed.

    A patch cannot change package.json or the lockfile without a person, so they stay equal.
    """
    folder, link = source / "node_modules", target / "node_modules"
    if not folder.is_dir():
        return  # An app without packages.
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(folder), str(link))
    else:
        link.symlink_to(folder, target_is_directory=True)


def read_outcomes(report: dict, workspace: Path) -> dict[str, str]:
    """Vitest writes the same format as Jest. Tests with equal names get a number."""
    outcomes: dict[str, str] = {}
    seen: Counter[str] = Counter()
    for file in report["testResults"]:
        path = Path(file["name"])
        inside = path.resolve().is_relative_to(workspace.resolve())
        name = path.resolve().relative_to(workspace.resolve()).as_posix() if inside else path.name
        if not file["assertionResults"] and file.get("status") == "failed":
            outcomes[f"{name} (loading)"] = "failed"
        for test in file["assertionResults"]:
            full = f"{name} > {test['fullName'].strip()}"
            seen[full] += 1
            outcomes[full if seen[full] == 1 else f"{full} #{seen[full]}"] = test["status"]
    return outcomes


def _scripts(workspace: Path) -> dict[str, str]:
    return json.loads((workspace / "package.json").read_text("utf-8")).get("scripts", {})


def _npm_cache() -> Path | None:
    """Downloaded packages are public, so using this user's cache gives nothing away."""
    choices = [os.environ.get("NPM_CONFIG_CACHE"), Path.home() / ".npm"]
    if local := os.environ.get("LOCALAPPDATA"):
        choices.insert(1, Path(local) / "npm-cache")
    return next((Path(c) for c in choices if c and Path(c).is_dir()), None)


def _last_words(done: Completed) -> str:
    lines = [line.strip() for line in [*done.out.splitlines(), *done.err.splitlines()]]
    lines = [line for line in lines if line and not line.startswith(("npm ", ">"))]
    telling = [line for line in lines if "error" in line.lower()]
    return (telling or lines or [f"exit code {done.code}"])[0][:300]
