"""Promises about the scan as a whole: it is read-only, safe and honest about gaps."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from conftest import find

from architect.app.cli import main
from architect.core.process import ToolError
from architect.features.scan import service
from architect.features.scan.data.source_tree import load_tree, role_of
from architect.features.scan.domain.models import Kind, Role, Verdict


def snapshot(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file()
    }


def git(root: Path, *args: str) -> None:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", *identity, *args], cwd=root, check=True, capture_output=True)


def test_scan_changes_nothing_and_runs_nothing(repo, tmp_path):
    marker = tmp_path / "executed"
    bomb = f"from pathlib import Path\nPath({str(marker)!r}).write_text('x')\n"
    root = repo(
        {
            "app.py": bomb,
            "setup.py": bomb,
            "json.py": bomb,
            "bandit.py": bomb,
            "conftest.py": bomb,
            "pylintrc": "[MAIN]\ninit-hook=" + "; ".join(bomb.splitlines()),
        }
    )
    git(root, "init")
    git(root, "add", ".")
    git(root, "commit", "-m", "x")
    before = snapshot(root)
    assert main(["scan", str(root), "--out", str(tmp_path / "out")]) == 0
    assert snapshot(root) == before
    assert not marker.exists()


def test_report_files_are_written_outside_the_repo(repo, tmp_path, capsys):
    root = repo({"app.py": "def _old():\n    pass\n"})
    assert main(["scan", str(root), "--out", str(tmp_path / "out")]) == 0
    data = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assert data["schema"] == 1
    assert data["findings"][0]["symbol"] == "_old"
    assert data["findings"][0]["verdict"] == "candidate"
    assert "**`_old`** unused function" in (tmp_path / "out" / "report.md").read_text("utf-8")
    assert "Nothing in the scanned repo was changed." in capsys.readouterr().out


def test_output_inside_the_repo_is_refused(repo, capsys):
    root = repo({"app.py": "x = 1\n"})
    assert main(["scan", str(root), "--out", str(root / "out")]) == 2
    assert not (root / "out").exists()
    assert "never writes into the scanned repo" in capsys.readouterr().err


def test_missing_folder_is_an_error(tmp_path, capsys):
    assert main(["scan", str(tmp_path / "nope")]) == 2
    assert "is not a folder" in capsys.readouterr().err


def test_crashed_check_is_reported_as_a_gap(repo, monkeypatch):
    def broken(*_args):
        raise ToolError("bandit is not installed")

    monkeypatch.setattr(service, "find_security_issues", broken)
    report = service.scan(repo({"app.py": "x = 1\n"}))
    assert [s.what for s in report.skipped] == ["security check"]


def test_unreadable_file_is_reported_as_a_gap(repo):
    report = service.scan(repo({"good.py": "def _old():\n    pass\n", "bad.py": "def (:\n"}))
    assert [s.what for s in report.skipped] == ["bad.py"]
    assert find(report.findings, "_old")


def test_git_state_and_ignored_files(repo):
    root = repo({"app.py": "x = 1\n", ".gitignore": "junk/\n", "junk/a.py": "y = 1\n"})
    git(root, "init")
    git(root, "add", ".")
    git(root, "commit", "-m", "x")
    tree = load_tree(root)
    assert [f.path for f in tree.python] == ["app.py"]
    assert tree.git.commit and not tree.git.dirty
    (root / "app.py").write_text("x = 2\n", encoding="utf-8")
    assert load_tree(root).git.dirty


def test_complexity_and_security_are_report_only(repo):
    branches = "\n".join(f"    if x == {n}:\n        return {n}" for n in range(12))
    shell = "import subprocess\n\nsubprocess.call('ls', shell=True)\n"
    code = f"{shell}\ndef pick(x):\n{branches}\n\npick(1)\n"
    report = service.scan(repo({"app.py": code}))
    assert find(report.of(Kind.COMPLEXITY), "pick").proofs == ("complexity 13, above 10",)
    assert "B602" in {f.symbol for f in report.of(Kind.SECURITY)}
    kinds = (Kind.COMPLEXITY, Kind.SECURITY)
    assert {f.verdict for k in kinds for f in report.of(k)} == {Verdict.REPORT_ONLY}


def test_finding_id_survives_moved_lines(dead_code):
    code = "def _old():\n    pass\n"
    first = find(dead_code({"app.py": code}), "_old")
    second = find(dead_code({"app.py": "# one\n# two\n" + code}), "_old")
    assert first.locations != second.locations
    assert first.id == second.id


def test_every_finding_has_its_own_id(repo):
    code = "class A:\n    def _go(self):\n        self._x = 1\n        self._x = 2\n\nA()._go()\n"
    findings = service.scan(repo({"app.py": code + "assert A\nassert A()\n"})).findings
    assert len(findings) == 4
    assert len({f.id for f in findings}) == 4


def test_roles():
    assert role_of("pkg/core.py") is Role.SOURCE
    assert role_of("tests/helpers.py") is Role.TEST
    assert role_of("pkg/test_core.py") is Role.TEST
    assert role_of("docs/conf.py") is Role.SUPPORT
