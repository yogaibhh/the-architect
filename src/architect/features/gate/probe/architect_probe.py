"""Pytest plugin that records what a test run did. Runs inside the scanned repo's Python.

It uses only the standard library, so the repo needs nothing but pytest. Results go to the
file named by ARCHITECT_OUT, written once at the very end. A missing file means the run died.
"""

import atexit
import errno
import json
import os
import re
import sys

ROOT = os.path.normcase(os.path.realpath(os.environ["ARCHITECT_ROOT"])) + os.sep
OUT = os.environ["ARCHITECT_OUT"]
MAX_CALLS = 8
_MONITOR = sys.monitoring
_TOOL = 4

outcomes = {}
lines = {}
calls = {}
_paths = {}


def _relative(filename):
    """Path inside the repo with forward slashes, or None for any other file."""
    if filename.startswith("<"):  # Code made by exec() has no real file.
        return None
    if filename not in _paths:
        full = os.path.normcase(os.path.realpath(filename))
        inside = full.startswith(ROOT)
        _paths[filename] = (
            os.path.realpath(filename)[len(ROOT) :].replace("\\", "/") if inside else None
        )
    return _paths[filename]


def _on_line(code, line):
    path = _relative(code.co_filename)
    if path is not None:
        lines.setdefault(path, set()).add(line)
    return _MONITOR.DISABLE


def _on_start(code, _offset):
    path = _relative(code.co_filename)
    if path is None or code.co_name.startswith("<"):
        return _MONITOR.DISABLE
    seen = calls.setdefault(f"{path}::{code.co_qualname}", [])
    if len(seen) >= MAX_CALLS:
        return _MONITOR.DISABLE
    values = sys._getframe(1).f_locals
    count = code.co_argcount + code.co_kwonlyargcount
    seen.append([shape(values.get(name)) for name in code.co_varnames[:count]])


def shape(value, depth=0):
    """Describe a value well enough to invent similar ones. Never keeps the value itself,
    except short text and small numbers, which often have a fixed set of meanings."""
    kind = type(value)
    if value is None or kind is bool:
        return [kind.__name__]
    if kind in (int, float):
        return [kind.__name__, value] if abs(value) < 10**6 else [kind.__name__]
    if kind is str:
        return ["str", value] if len(value) <= 80 else ["str"]
    if kind is bytes:
        return ["bytes"]
    if depth < 3 and kind in (list, tuple, set, frozenset):
        return [kind.__name__, [shape(v, depth + 1) for v in list(value)[:5]]]
    if depth < 3 and kind is dict:
        pairs = list(value.items())[:8]
        return ["dict", [[shape(k, depth + 1), shape(v, depth + 1)] for k, v in pairs]]
    return ["object", f"{kind.__module__}.{kind.__qualname__}"]


def _guard_network(event, args):
    if event in ("socket.connect", "socket.sendto"):
        address = args[1]
        host = address[0] if isinstance(address, tuple) else ""
        if host not in ("", "localhost", "::1") and not str(host).startswith("127."):
            raise ConnectionRefusedError("the gate blocks connections to other computers")


def _guard_windows(event, args):
    """Stop tests from opening a file in another program, such as an editor or a browser.

    Windows does that when a test runs a script it has no interpreter for, like `hook.sh`. The
    window then stays open, and the test waits until somebody closes it.
    """
    target = None
    if event in ("os.startfile", "webbrowser.open"):
        target = args[0]
    elif os.name == "nt" and event == "os.system":
        target = _document(os.fsdecode(args[0]), None)
    elif os.name == "nt" and event == "subprocess.Popen" and isinstance(args[1], str):
        shell = re.search(r"cmd(?:\.exe)?\"? /[ck] (.+)", args[1], re.IGNORECASE | re.DOTALL)
        target = _document(shell[1], args[2]) if shell else None
    if target:
        raise OSError(errno.ENOEXEC, "the gate does not open files in other programs", str(target))


def _document(command, folder):
    """The file this shell command would open, or None if it starts a program."""
    command = command.strip()
    programs = os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").lower().split(";")
    # The shell drops one pair of quotes around the whole command, so try both readings.
    for text in (command, command[1:-1] if command[:1] == command[-1:] == '"' else ""):
        name = text[1:].partition('"')[0] if text[:1] == '"' else text.partition(" ")[0]
        path = os.path.join(folder or os.getcwd(), name)
        if name and os.path.isfile(path) and os.path.splitext(path)[1].lower() not in programs:
            return path
    return None


sys.addaudithook(_guard_network)
sys.addaudithook(_guard_windows)
_MONITOR.use_tool_id(_TOOL, "architect")
_MONITOR.register_callback(_TOOL, _MONITOR.events.LINE, _on_line)
_MONITOR.register_callback(_TOOL, _MONITOR.events.PY_START, _on_start)
_MONITOR.set_events(_TOOL, _MONITOR.events.LINE | _MONITOR.events.PY_START)

# Without this, a run that never starts a session would end in unrelated errors from here.
atexit.register(_MONITOR.set_events, _TOOL, 0)

_RANK = ["passed", "xfailed", "xpassed", "skipped", "failed", "error"]


def _record(name, outcome):
    worst = max(outcomes.get(name, "passed"), outcome, key=_RANK.index)
    outcomes[name] = worst


def pytest_runtest_logreport(report):
    if hasattr(report, "wasxfail"):
        _record(report.nodeid, "xfailed" if report.skipped else "xpassed")
    elif report.failed:
        _record(report.nodeid, "failed" if report.when == "call" else "error")
    elif report.skipped:
        _record(report.nodeid, "skipped")
    elif report.when == "call":
        _record(report.nodeid, "passed")


def pytest_collectreport(report):
    if report.failed:
        _record(f"{report.nodeid} (loading)", "error")


def pytest_sessionfinish(session, exitstatus):
    _MONITOR.set_events(_TOOL, 0)
    modules = {}
    for name, module in list(sys.modules.items()):
        file = getattr(module, "__file__", None)
        if isinstance(file, str):
            modules[name] = file
    result = {
        "exit": int(exitstatus),
        "outcomes": outcomes,
        "lines": {path: sorted(found) for path, found in lines.items()},
        "calls": calls,
        "modules": modules,
    }
    with open(OUT, "w", encoding="utf-8") as file:
        json.dump(result, file)
