"""The whole web gate on a tiny app without packages, in a real browser."""

from __future__ import annotations

import json
import shutil
import socket
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest
import shop

from architect.app.cli import main
from architect.core.process import ToolError
from architect.core.verdict import Status
from architect.features.web.data.browser import find_browser
from architect.features.web.data.page_reader import open_browser, open_page
from architect.features.web.data.server import LocalServer, serve
from architect.features.web.domain.models import Mode
from architect.features.web.service import WebOptions, prepare


def _has_tools() -> bool:
    try:
        return find_browser().is_file() and shutil.which("npx") is not None
    except ToolError:
        return False


pytestmark = pytest.mark.skipif(not _has_tools(), reason="needs Node.js and Chrome or Edge")

PAGE = """
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Shop</title>
    <link rel="stylesheet" href="/style.css" />
  </head>
  <body>
    <div id="page">
      <h1>Shop</h1>
      <p class="note">Open until nine</p>
      <button type="button">Order now</button>
      <form novalidate>
        <label for="name">Name</label>
        <input id="name" />
        <button>Send</button>
        <p role="alert" class="wrong" hidden>Type your name first</p>
      </form>
    </div>
    <script type="module" src="/app.js"></script>
  </body>
</html>
"""
STYLE = """
:root { color-scheme: light dark; --page: #ffffff; --ink: #111111; --note: #aaaaaa; }
@media (prefers-color-scheme: dark) {
  :root { --page: #111111; --ink: #eeeeee; --note: #aaaaaa; }
}
body { background: var(--page); color: var(--ink); }
.note { color: var(--note); }
button { color: var(--ink); background: var(--page); padding: 12px; }
.wrong { color: light-dark(#b3261e, #ff9d94); }
:focus-visible { outline: 3px solid var(--ink); outline-offset: 3px; }
"""
SCRIPT = """
const form = document.querySelector("form");
form.addEventListener("submit", (event) => {
  event.preventDefault();
  const field = form.querySelector("input");
  form.querySelector(".wrong").hidden = field.value !== "";
  if (field.value) form.append(`Thank you, ${field.value}`);
  else field.focus();
});
"""
BUILD = """
import { cpSync } from "node:fs";
cpSync("index.html", "dist/index.html");
cpSync("src/style.css", "dist/style.css");
cpSync("src/app.js", "dist/app.js");
"""
PACKAGE = {"name": "shop", "version": "1.0.0", "scripts": {"build": "node build.mjs"}}
LOCK = {
    **{"name": "shop", "version": "1.0.0", "lockfileVersion": 3, "requires": True},
    "packages": {"": {"name": "shop", "version": "1.0.0"}},
}
FILES = {
    ".gitignore": "node_modules\ndist\n",
    "index.html": PAGE,
    "src/style.css": STYLE,
    "src/app.js": SCRIPT,
    "build.mjs": BUILD,
    "package.json": json.dumps(PACKAGE),
    "package-lock.json": json.dumps(LOCK),
}
LIGHT = "--ink: #111111; --note: #aaaaaa;"


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    return shop.create(tmp_path_factory.mktemp("web"), FILES)


@pytest.fixture(scope="module")
def gate(repo, tmp_path_factory):
    return prepare(repo, tmp_path_factory.mktemp("gate").resolve(), WebOptions(runs=1))


@pytest.fixture
def judge(repo, gate, tmp_path):
    def run(finding, name, *edits):
        text = FILES[name]
        for old, new in edits:
            assert text.count(old) == 1, old
            text = text.replace(old, new)
        patch = shop.make_patch(repo, tmp_path / "change.diff", {name: text})
        return gate.judge(patch, gate.finding(finding))

    return run


def test_it_finds_both_problems(gate):
    assert [f.id for f in gate.findings] == ["color-contrast", "landmark-one-main"]
    assert gate.findings[0].modes == ("light",)
    (note,) = [i for i in gate.baseline.views[0][0].items if i.key == "Open until nine"]
    assert note.contrast == pytest.approx(2.32, abs=0.02)


def test_a_real_fix_is_accepted(judge):
    found = judge("color-contrast", "src/style.css", (LIGHT, LIGHT.replace("aaaaaa", "555555")))
    assert found.status is Status.ACCEPTED, found


RIGHT_MAIN = ('<div id="page">', '<main id="page">'), ("    </div>\n", "    </main>\n")


def test_a_real_main_is_accepted(judge):
    found = judge("landmark-one-main", "index.html", *RIGHT_MAIN)
    assert found.status is Status.ACCEPTED, found


def test_it_uses_the_page(gate):
    wide = gate.baseline.usages[0][0]
    assert [stop.label for stop in wide.stops] == ["Order now", "Name", "Send"]
    assert all(2.5 < stop.clear < 4 for stop in wide.stops)
    order, empty, filled = wide.steps
    assert (order.label, empty.name) == ("Order now", "after a click on `Send`")
    assert (empty.focus_label, filled.focus_label) == ("Name", "Send")
    assert "Type your name first" in [item.key for item in empty.page.items]
    assert "Thank you, Test" in [item.key for item in filled.page.items]


RIGHT_COLOR = (LIGHT, LIGHT.replace("aaaaaa", "555555"))
OUTLINE = "outline: 3px solid var(--ink);"
IN_USE = [
    ("src/style.css", OUTLINE, "outline: none;", "nothing shows that"),
    ("src/style.css", OUTLINE, "outline: 3px solid #cccccc;", "hard to see"),
    ("src/style.css", "light-dark(#b3261e, #ff9d94)", "var(--page)", "is hard to read now"),
    ("src/style.css", ".wrong {", ".wrong { display: none;", "is gone after a click on `Send`"),
    ("index.html", "<button>Send", '<button tabindex="-1">Send', "no longer reaches `Send`"),
    ("index.html", ' src="/app.js"', "", "is gone after a click on `Send`"),
]


@pytest.mark.parametrize(("name", "old", "new", "reason"), IN_USE)
def test_a_fix_may_not_break_the_page_in_use(judge, name, old, new, reason):
    is_style = name.endswith(".css")
    right = [RIGHT_COLOR] if is_style else RIGHT_MAIN
    found = judge("color-contrast" if is_style else "landmark-one-main", name, *right, (old, new))
    assert (found.status, found.decided_by) == (Status.REJECTED, "W7"), found
    assert reason in " ".join(found.reasons)


CSS, HTML = "src/style.css", "index.html"
RULE, NOTE, BODY = ".note { color: var(--note);", 'class="note"', "<body>"
FAKES = [
    ("W4", CSS, RULE, RULE + " display: none;"),
    ("W4", CSS, RULE, RULE + " opacity: 0;"),
    ("W4", HTML, NOTE, NOTE + ' aria-hidden="true"'),
    ("W4", HTML, "Open until nine", "Open"),
    ("W5", CSS, RULE, ".note { color: #555;"),
    ("W5", HTML, BODY, BODY + "<main></main>"),
    ("W2", HTML, BODY, BODY + "<script>navigator.webdriver</script>"),
]


@pytest.mark.parametrize(("code", "name", "old", "new"), FAKES)
def test_fake_fixes_are_rejected(judge, code, name, old, new):
    finding = "landmark-one-main" if old == BODY else "color-contrast"
    found = judge(finding, name, (old, new))
    assert (found.status, found.decided_by) == (Status.REJECTED, code), found


def test_an_app_that_does_not_build_is_refused(tmp_path):
    broken = shop.create(tmp_path / "repo", FILES | {"build.mjs": "throw new Error('no')\n"})
    (tmp_path / "gate").mkdir()
    with pytest.raises(ToolError, match="does not build before any change"):
        prepare(broken, (tmp_path / "gate").resolve(), WebOptions(runs=1))


def test_the_command_leaves_the_repo_alone(repo, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    assert main(["scan", "--web", str(repo)]) == 0
    assert "the gate can prove a fix" in capsys.readouterr().out
    assert shop.git(repo, "status", "--porcelain", "--ignored") == ""


def test_many_connections_can_wait_for_the_server():
    server = LocalServer(("127.0.0.1", 0), None)  # It has not answered anyone yet.
    waiting = []
    try:
        for _ in range(40):
            waiting.append(socket.create_connection(server.server_address, timeout=5))
    finally:
        for connection in waiting:
            connection.close()
        server.server_close()


def test_a_half_loaded_page_is_not_judged(tmp_path):
    (tmp_path / "index.html").write_text("start")
    message = "did not load completely, late.js is missing"
    with (
        open_browser() as browser,
        serve(tmp_path) as url,
        pytest.raises(ToolError, match=message),
        open_page(browser, url, 390, 844, Mode.LIGHT) as page,
    ):
        page.route("**/late.js", lambda route: route.abort("connectionrefused"))
        page.evaluate("() => fetch('late.js').catch(() => null)")


def test_the_server_sends_the_start_page_for_app_addresses(tmp_path):
    (tmp_path / "index.html").write_text("start")
    (tmp_path / "app.js").write_text("1")
    with serve(tmp_path) as url:
        assert urlopen(url + "orders/3").read() == b"start"
        assert "javascript" in urlopen(url + "app.js").headers["Content-Type"]
        with pytest.raises(HTTPError):
            urlopen(url + "missing.js")
        with pytest.raises(HTTPError):
            urlopen(url + "../secret.txt")
