"""The gate protects the repo, the user's secrets, and its own honesty."""

from __future__ import annotations

import json
import os
import sys
import textwrap
from pathlib import Path

import pytest
import shop
from shop import git, make_patch

from architect.app.cli import main
from architect.core.process import ToolError, ToolTimeout, run
from architect.features.gate.domain.models import Status
from architect.features.gate.service import GateOptions, prepare

PYTHON = Path(sys.executable)
CODE = "def used():\n    return 1\n\n\ndef _old():\n    return 2\n"
CLEAN = "def used():\n    return 1\n"
TEST = "import app\n\ndef test_used():\n    assert app.used() == 1\n"


def start(tmp_path, files, **options):
    repo = shop.create(tmp_path / "repo", files)
    folder = (tmp_path / "gate").resolve()
    folder.mkdir()
    settings = {"is_app": True, "python": PYTHON, "baseline_runs": 1} | options
    return repo, prepare(repo, folder, GateOptions(**settings))


def judge(repo, gate, tmp_path, files):
    (finding,) = [f for f in gate.report.findings if f.symbol == "_old"]
    return gate.judge(make_patch(repo, tmp_path / "p.diff", files), finding)


def test_secrets_stay_out(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOP_API_TOKEN", "secret")
    spy = """
    import os, pathlib, app

    def test_used():
        assert "SHOP_API_TOKEN" not in os.environ
        assert not pathlib.Path(".env").exists()
        assert "architect-" in str(pathlib.Path.home()) or "gate" in str(pathlib.Path.home())
        assert app.used() == 1
    """
    files = {"app.py": CODE, "tests/test_app.py": textwrap.dedent(spy), ".gitignore": ".env\n"}
    files["__main__.py"] = "import app\n"
    repo = shop.create(tmp_path / "repo", files)
    (repo / ".env").write_text("PASSWORD=secret\n")
    folder = (tmp_path / "gate").resolve()
    folder.mkdir()
    gate = prepare(repo, folder, GateOptions(is_app=True, python=PYTHON, baseline_runs=1))
    assert gate.baseline.passing == {"tests/test_app.py::test_used"}


def test_network_is_blocked(tmp_path):
    code = """
    import socket
    import app
    import pytest

    def test_used():
        with pytest.raises(ConnectionRefusedError, match="the gate blocks"):
            socket.create_connection(("192.0.2.1", 80), timeout=5)
        assert app.used() == 1
    """
    _, gate = start(tmp_path, {"app.py": CODE, "tests/test_app.py": textwrap.dedent(code)})
    assert len(gate.baseline.passing) == 1


@pytest.mark.skipif(os.name != "nt", reason="only Windows opens scripts in an editor")
def test_files_are_not_opened_in_other_programs(tmp_path):
    code = """
    import os, pathlib, subprocess, sys, webbrowser
    import app
    import pytest

    @pytest.mark.parametrize("name", ["hook.sh", "my hook.sh"])
    def test_script(tmp_path, name):
        script = tmp_path / name
        script.write_text("echo hi")
        for start in (
            lambda: subprocess.run([str(script)], shell=True),
            lambda: subprocess.run([name], shell=True, cwd=tmp_path),
            lambda: subprocess.run(["cmd", "/c", str(script)]),
            lambda: os.system(f'"{script}"'),
            lambda: os.startfile(script),
            lambda: webbrowser.open(script.as_uri()),
        ):
            with pytest.raises(OSError, match="does not open files"):
                start()

    def test_programs_still_run(tmp_path):
        script = tmp_path / "my hook.bat"
        script.write_text("@exit 3")
        assert subprocess.run([str(script)], shell=True).returncode == 3
        assert os.system(f'"{script}"') == 3
        run = [sys.executable, "-c", "raise SystemExit(4)"]
        assert subprocess.run(run, shell=True).returncode == 4
        assert subprocess.run("echo hi", shell=True).returncode == 0
        assert app.used() == 1
    """
    _, gate = start(tmp_path, {"app.py": CODE, "tests/test_app.py": textwrap.dedent(code)})
    assert len(gate.baseline.passing) == 3, gate.baseline.stable


def test_uncommitted_changes_are_refused(tmp_path):
    repo = shop.create(tmp_path / "repo", {"app.py": CODE})
    (repo / "app.py").write_text("x = 1\n")
    with pytest.raises(ToolError, match="uncommitted changes"):
        prepare(repo, tmp_path, GateOptions(python=PYTHON))


def test_unstable_tests_are_ignored_and_reported(tmp_path):
    flaky = """
    import pathlib, app

    def test_flaky():
        flag = pathlib.Path("flag")
        seen = flag.exists()
        flag.touch()
        assert seen

    def test_used():
        assert app.used() == 1
    """
    files = {"app.py": CODE, "tests/test_app.py": textwrap.dedent(flaky)}
    repo, gate = start(tmp_path, files, baseline_runs=2)
    assert gate.baseline.unstable == ("tests/test_app.py::test_flaky",)
    judgement = judge(repo, gate, tmp_path, {"app.py": CLEAN})
    assert judgement.status is Status.ACCEPTED, judgement
    assert "1 tests ignored" in " ".join(judgement.checks[2].reasons)


def test_repo_without_tests_needs_a_person(tmp_path):
    repo, gate = start(tmp_path, {"app.py": CODE + "\n\nused()\n"})
    judgement = judge(repo, gate, tmp_path, {"app.py": CLEAN + "\n\nused()\n"})
    assert judgement.status is Status.NEEDS_DECISION
    assert "no test passes" in judgement.reasons[0]


def test_file_that_no_test_loads_needs_a_person(tmp_path):
    files = {"app.py": CLEAN, "other.py": "def _old():\n    return 2\n", "tests/test_app.py": TEST}
    repo, gate = start(tmp_path, files)
    judgement = judge(repo, gate, tmp_path, {"other.py": "\n"})
    assert judgement.status is Status.NEEDS_DECISION, judgement
    assert "no test loads other.py" in judgement.reasons[0]


def test_wrong_pytest_settings_are_explained(tmp_path):
    files = {
        "app.py": CODE,
        "tests/test_app.py": TEST,
        "pytest.ini": "[pytest]\naddopts = --nope\n",
    }
    with pytest.raises(ToolError, match="unrecognized arguments: --nope"):
        start(tmp_path, files)


def test_installed_copy_is_noticed(tmp_path):
    installed = tmp_path / "installed"
    shop.write(installed, {"app.py": CODE})
    loader = f"import sys\nsys.path.insert(0, {str(installed)!r})\n"
    files = {"app.py": CODE, "tests/conftest.py": loader, "tests/test_app.py": TEST}
    with pytest.raises(ToolError, match="not from the code under test"):
        start(tmp_path, files)


def test_time_limit_also_stops_child_processes(tmp_path):
    late = tmp_path / "late"
    child = f"import time, pathlib; time.sleep(4); pathlib.Path({str(late)!r}).touch()"
    parent = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {child!r}])"
    with pytest.raises(ToolTimeout):
        run([sys.executable, "-c", parent], tmp_path, timeout=1.5)
    with pytest.raises(ToolTimeout):
        run([sys.executable, "-c", "import time; time.sleep(9)"], tmp_path, timeout=3.5)
    assert not late.exists()


def test_command_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    repo = shop.create(tmp_path / "repo", {"app.py": CODE, "tests/test_app.py": TEST})
    assert main(["scan", str(repo), "--app", "--out", str(tmp_path / "out")]) == 0
    report = json.loads((tmp_path / "out/report.json").read_text(encoding="utf-8"))
    (finding,) = report["findings"]
    good = make_patch(repo, tmp_path / "good.diff", {"app.py": CLEAN})
    bad = make_patch(repo, tmp_path / "bad.diff", {"app.py": CLEAN.replace("1", "3")})
    before = git(repo, "status", "--porcelain"), git(repo, "rev-parse", "HEAD")
    base = ["gate", str(repo), "--app", "--python", str(PYTHON), "--runs", "1", "--finding"]

    assert main([*base, finding["id"], "--patch", str(good)]) == 0
    assert "Accepted." in capsys.readouterr().out
    assert main([*base, finding["id"], "--patch", str(bad)]) == 1
    out = capsys.readouterr().out
    assert "Rejected." in out and "also changes `used`" in out and "did not run" in out
    assert main([*base, "0000000000", "--patch", str(good)]) == 2
    assert "there is no finding 0000000000" in capsys.readouterr().err

    log = (tmp_path / "home/.architect/runs.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(row)["status"] for row in log] == ["accepted", "rejected"]
    assert (git(repo, "status", "--porcelain"), git(repo, "rev-parse", "HEAD")) == before
