"""The accuracy check must never lose verdicts or hide why a part of it failed."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import sysconfig
import venv
from pathlib import Path

import shop

RUNNER = Path(__file__).parent.parent / "bench" / "gate_check" / "run.py"
ROUND = """
from run import GOOD, Case, Repo

REPOS = [Repo("shop", "", {commit!r}, is_app=True), Repo("moved", "", "0000000", is_app=True)]
OLD = "def _old_discount(price):\\n    return math.floor(price * 0.9)\\n\\n\\n"
EDITS = (("shop/prices.py", "import math\\n\\n", ""), ("shop/prices.py", OLD, ""))
WITNESS = "from shop.prices import total; print(total([1, 2]))"
CASES = [
    Case("A1", "shop", "_old_discount", GOOD, "remove dead code", EDITS, WITNESS),
    Case("A2", "moved", "_old_discount", GOOD, "the repo is at another commit", EDITS, WITNESS),
]
"""


def test_a_failing_part_is_reported_and_the_other_verdicts_are_kept(tmp_path):
    for name in ("shop", "moved"):
        shop.create(tmp_path / "repos" / name, shop.FILES)
        _make_python(tmp_path / "pythons" / name)
    commit = shop.git(tmp_path / "repos" / "shop", "rev-parse", "HEAD").strip()
    (tmp_path / "small_round.py").write_text(ROUND.format(commit=commit), encoding="utf-8")
    out = tmp_path / "out.json"
    folders = ["--repos", tmp_path / "repos", "--pythons", tmp_path / "pythons", "--out", out]
    done = subprocess.run(
        [sys.executable, str(RUNNER), "small_round", *map(str, folders), "--workers", "2"],
        env=os.environ | {"PYTHONPATH": str(tmp_path)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    assert done.returncode != 0
    assert "no verdict for: [['A2']]" in done.stderr
    assert "the cases are for 0000000" in done.stdout
    (row,) = json.loads(out.read_text(encoding="utf-8"))
    assert (row["id"], row["status"], row["label_confirmed"]) == ("A1", "accepted", True)


def _make_python(folder: Path) -> None:
    """A separate Python that borrows pytest from the one that runs this test."""
    venv.create(folder, with_pip=False)
    paths = {"base": str(folder), "platbase": str(folder)}
    packages = Path(sysconfig.get_path("purelib", vars=paths))
    (packages / "borrowed.pth").write_text(sysconfig.get_path("purelib"), encoding="utf-8")
