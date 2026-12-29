"""Find accessibility problems in a web app, and judge patches that promise to fix one."""

from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from architect.core.process import ToolError
from architect.core.verdict import CheckResult, Judgement, Outcome, Status, status_of
from architect.core.workspace import (
    PatchError,
    RepoNotReady,
    apply_patch,
    clean_commit,
    clone,
    read_diff,
)
from architect.features.web.data.lighthouse import run_audits
from architect.features.web.data.node_app import NodeApp, share_packages
from architect.features.web.data.page_reader import read_views
from architect.features.web.data.page_user import read_usage
from architect.features.web.data.server import serve
from architect.features.web.domain import content, design, goal, scope, static, tests, usage
from architect.features.web.domain.audits import SUPPORTED, find_findings, unstable_audits
from architect.features.web.domain.changes import read_lines
from architect.features.web.domain.models import WebBaseline, WebChange, WebFinding


@dataclass(frozen=True)
class WebOptions:
    output: str = "dist"
    """The folder that `npm run build` writes to."""
    runs: int = 3
    """Lighthouse runs per colour mode."""
    timeout: float = 600


@dataclass(frozen=True)
class WebGate:
    """An app that has been measured and is ready to judge patches."""

    commit: str
    options: WebOptions
    before: Path
    folder: Path
    app: NodeApp
    baseline: WebBaseline
    findings: tuple[WebFinding, ...]

    def finding(self, finding_id: str) -> WebFinding:
        for finding in self.findings:
            if finding.id == finding_id:
                if finding_id not in SUPPORTED:
                    raise LookupError(f"this version does not judge fixes for {finding_id} yet")
                return finding
        raise LookupError(f"there is no finding {finding_id} in commit {self.commit[:10]}")

    def judge(self, patch: Path, finding: WebFinding) -> Judgement:
        """Run every check in order and stop at the first rejection."""
        checks: list[CheckResult] = []
        after = self.folder / f"after-{time.time_ns()}"
        try:
            clone(self.before, self.commit, after)
            files = apply_patch(after, patch.resolve())
            change = WebChange(finding, files, read_lines(read_diff(after)))
            for check in self._checks(change, after):
                checks.append(check())
                if checks[-1].outcome is Outcome.REJECTED or checks[-1].final:
                    break
        except PatchError as exc:
            checks.append(CheckResult(scope.CODE, scope.NAME, Outcome.REJECTED, (str(exc),)))
        except ToolError as exc:
            return Judgement(Status.NOT_FINISHED, tuple(checks), str(exc))
        return Judgement(status_of(checks), tuple(checks))

    def _checks(self, change: WebChange, after: Path) -> list[Callable[[], CheckResult]]:
        views: list = []

        def check_content() -> CheckResult:
            with serve(after / self.options.output) as url:
                views.extend(read_views(url))
            return content.check_content(change.finding.id, self.baseline.views, tuple(views))

        def check_goal() -> CheckResult:
            now = tuple(views)
            if problems := goal.check_page(change.finding, self.baseline.views[0], now):
                return goal.rejected(problems)
            with serve(after / self.options.output) as url:
                runs = run_audits(url, self.app.scratch, self.options.runs)
            return goal.check_goal(change.finding, self.baseline.runs, runs)

        def check_design() -> CheckResult:
            texts = self.baseline.texts
            return design.check_design(change, texts, self.baseline.views, tuple(views))

        def check_usage() -> CheckResult:
            with serve(after / self.options.output) as url:
                now = read_usage(url)
            return usage.check_usage(change.finding.id, self.baseline.usages, now)

        return [
            lambda: scope.check_scope(change),
            lambda: self._check_static(change, after),
            lambda: tests.check_tests(
                self.baseline.tests,
                self.app.test(after),
                touches_components=scope.touches_components(change),
            ),
            check_content,
            check_goal,
            check_design,
            check_usage,
        ]

    def _check_static(self, change: WebChange, after: Path) -> CheckResult:
        if tricks := static.check_lines(change):
            return tricks
        share_packages(self.before, after)
        if error := self.app.build(after):
            return static.judge_build(error, (None, None, ""))
        passed, message = self.app.lint(after)
        return static.judge_build(None, (self.baseline.lint_passed, passed, message))


def prepare(repo: Path, folder: Path, options: WebOptions) -> WebGate:
    """Copy the app into `folder`, build it and measure how it behaves today."""
    commit, before, app = _build(repo, folder, options)
    with serve(before / options.output) as url, ThreadPoolExecutor(1) as pool:
        pages = pool.submit(lambda: [(read_views(url), read_usage(url)) for _ in range(2)])
        lint_passed, _ = app.lint(before)
        reports = (app.test(before), app.test(before))
        runs = run_audits(url, app.scratch, options.runs)
        views, usages = zip(*pages.result(), strict=True)
        baseline = WebBaseline(runs, views, reports, lint_passed, usages, _read_texts(before))
    return WebGate(commit, options, before, folder, app, baseline, _findings(runs))


def scan(repo: Path, folder: Path, options: WebOptions) -> tuple[str, tuple[WebFinding, ...]]:
    """Only look for problems. Returns the commit and what is wrong with it."""
    commit, before, app = _build(repo, folder, options)
    with serve(before / options.output) as url:
        return commit, _findings(run_audits(url, app.scratch, options.runs))


def _build(repo: Path, folder: Path, options: WebOptions) -> tuple[str, Path, NodeApp]:
    repo = repo.resolve()
    commit = clean_commit(repo)
    before = clone(repo, commit, folder / "before")
    scratch = folder / "scratch"
    scratch.mkdir()
    app = NodeApp(scratch, options.timeout, options.output)
    app.install(before)
    if error := app.build(before):
        raise RepoNotReady(f"the app does not build before any change: {error}")
    return commit, before, app


def _findings(runs) -> tuple[WebFinding, ...]:
    if unstable := unstable_audits(runs):
        names = ", ".join(unstable)
        raise RepoNotReady(f"these audits change between runs of the same page: {names}")
    return tuple(find_findings(runs))


def _read_texts(workspace: Path) -> dict[str, str]:
    files = [f for f in (workspace / "src").rglob("*") if f.suffix.lower() in scope.SOURCE]
    files += [f for name in ("index.html", design.GUIDE) if (f := workspace / name).is_file()]
    return {f.relative_to(workspace).as_posix(): f.read_text("utf-8", "replace") for f in files}
