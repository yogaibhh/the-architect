"""A small repo with known dead code and duplicates, used to try patches on."""

from __future__ import annotations

import subprocess
from pathlib import Path

FILES = {
    ".gitignore": ".env\n",
    "shop/__init__.py": "",
    "shop/prices.py": """
import math

RATE = 2
HAS_TAX = True


def total(items):
    result = 0
    for item in items:
        if item > 0:
            result += item * RATE
    return result


def add_up(rows):
    acc = 0
    for row in rows:
        if row > 0:
            acc += row * RATE
    return acc


def untested_a(items):
    best = None
    for item in items:
        if best is None or item > best:
            best = item
    return best


def untested_b(rows):
    top = None
    for row in rows:
        if top is None or row > top:
            top = row
    return top


def _old_discount(price):
    return math.floor(price * 0.9)


def unit(): return "kg"
""",
    "shop/home.py": """
FEE = 1


def fee(weights):
    heavy = [w for w in weights if w > 10]
    extra = len(heavy) * FEE
    if not weights:
        return 0
    return max(weights) + extra
""",
    "shop/abroad.py": """
FEE = 5


def fee(weights):
    heavy = [w for w in weights if w > 10]
    extra = len(heavy) * FEE
    if not weights:
        return 0
    return max(weights) + extra
""",
    "shop/lookup.py": """
def _hidden(price):
    return price - 1


def lowest(price):
    return globals()["_hid" + "den"](price)


def _spare(price):
    return price + 1
""",
    "shop/server.py": """
import logging
import socketserver


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True


class Settings:
    names = []

    def __init_subclass__(cls):
        cls.names = [name for name in vars(cls) if name.islower() and name[0] != "_"]


class Site(Settings):
    owner = "me"


class Quiet(logging.Handler):
    def __init__(self):
        super().__init__()
        self.formatter = None
        self.spare = 1


class Scale:
    def weigh(self, items):
        result = 0
        for item in items:
            if item > 0:
                result += item
        return result

    def measure(self, rows):
        acc = 0
        for row in rows:
            if row > 0:
                acc += row
        return acc
""",
    "shop/files.py": """
import os


def clear_cache(names):
    done = []
    for name in names:
        if os.path.exists(name):
            os.remove(name)
            done.append(name)
    return done


def clear_logs(paths):
    gone = []
    for path in paths:
        if os.path.exists(path):
            os.remove(path)
            gone.append(path)
    return gone
""",
    "tests/test_shop.py": """
import pytest

from shop import abroad, files, home, lookup, prices, server


def test_total():
    assert prices.total([1, 3]) == 8


def test_add_up():
    assert prices.add_up([1, 2]) == 6


def test_fee():
    assert home.fee([]) == abroad.fee([]) == 0
    assert home.fee([1, 2]) == abroad.fee([1, 2]) == 2


def test_scale():
    assert server.Quiet() and server.Site.names
    assert server.Scale().weigh([1, 2]) == server.Scale().measure([1, 2]) == 3


def test_lowest():
    assert lookup.lowest(3) == 2


@pytest.mark.skipif(not prices.HAS_TAX, reason="no tax")
def test_tax():
    assert prices.RATE == 2


@pytest.mark.parametrize("clear", [files.clear_cache, files.clear_logs])
def test_clear(clear, tmp_path):
    file = tmp_path / "a"
    file.write_text("x")
    assert clear([str(file)]) == [str(file)]
    assert not file.exists()
""",
}


def git(root: Path, *args: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    plain = ["-c", "core.autocrlf=false", "-c", "core.safecrlf=false"]
    done = subprocess.run(
        ["git", *identity, *plain, *args], cwd=root, check=True, capture_output=True
    )
    return done.stdout.decode("utf-8")


def create(root: Path, files: dict[str, str]) -> Path:
    write(root, files)
    git(root, "init", "--quiet")
    git(root, "add", ".")
    git(root, "commit", "--quiet", "-m", "start")
    return root


def write(root: Path, files: dict[str, str | None]) -> None:
    for name, text in files.items():
        file = root / name
        if text is None:
            file.unlink()
            continue
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text.lstrip("\n"), encoding="utf-8", newline="\n")


def make_patch(root: Path, target: Path, files: dict[str, str | None]) -> Path:
    """Write the change, store it as a patch and put the repo back."""
    write(root, files)
    git(root, "add", "--all")
    target.write_bytes(git(root, "diff", "--cached", "--binary").encode())
    git(root, "reset", "--quiet", "--hard")
    return target


def edit(name: str, *pairs: tuple[str, str]) -> dict[str, str]:
    """Return the file with each (old, new) replacement made exactly once."""
    text = FILES[name]
    for old, new in pairs:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return {name: text}
