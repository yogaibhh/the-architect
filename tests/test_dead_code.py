"""Each trap is code that looks dead to a name search but is not safely removable."""

from __future__ import annotations

import pytest
from conftest import find

from architect.features.scan.domain.models import Verdict


def verdict_of(findings, symbol):
    return find(findings, symbol).verdict


def test_plain_dead_function_is_a_candidate(dead_code):
    findings = dead_code({"app.py": "def main():\n    pass\n\ndef _old():\n    pass\n\nmain()\n"})
    finding = find(findings, "_old")
    assert finding.verdict is Verdict.CANDIDATE
    assert len(finding.proofs) == 2


def test_used_code_is_not_reported(dead_code):
    findings = dead_code({"app.py": "def main():\n    pass\n\nmain()\n"})
    assert findings == []


TRAPS = {
    "decorator": (
        {"app.py": "from web import route\n\n@route('/')\ndef handler():\n    pass\n"},
        "handler",
        "decorator @route",
    ),
    "string lookup": (
        {
            "app.py": "import ops\nTASKS = ['export']\nprint(ops, TASKS)\n",
            "ops.py": "def export():\n    pass\n",
        },
        "export",
        "appears in a string",
    ),
    "dotted string": (
        {
            "app.py": "JOB = 'ops.tasks:cleanup'\nprint(JOB)\n",
            "ops/tasks.py": "def cleanup():\n    pass\n",
        },
        "cleanup",
        "appears in a string",
    ),
    "f-string name": (
        {
            "app.py": """
            class Shell:
                def run(self, name):
                    return getattr(self, f"do_{name}")()
                def do_quit(self):
                    return 1
            Shell().run(input())
            """
        },
        "Shell.do_quit",
        "built at runtime",
    ),
    "concatenated name": (
        {
            "app.py": "import ops\nprint(getattr(ops, 'on_' + input()))\n",
            "ops.py": "def on_start():\n    pass\n",
        },
        "on_start",
        "built at runtime",
    ),
    "fully computed name": (
        {
            "app.py": "import ops\nprint(getattr(ops, input()))\n",
            "ops.py": "def export():\n    pass\n",
        },
        "export",
        "looked up at runtime",
    ),
    "globals": (
        {"app.py": "def export():\n    pass\n\nglobals()[input()]()\n"},
        "export",
        "looked up at runtime",
    ),
    "entry point in config": (
        {
            "app.py": "def start():\n    pass\n",
            "pyproject.toml": "[project.scripts]\ntool = 'app:start'\n",
        },
        "start",
        "mentioned in pyproject.toml:2",
    ),
    "outside base class": (
        {
            "app.py": """
            from http.server import BaseHTTPRequestHandler
            class Handler(BaseHTTPRequestHandler):
                def do_GET(self):
                    pass
            print(Handler)
            """
        },
        "Handler.do_GET",
        "base class BaseHTTPRequestHandler",
    ),
    "optional import": (
        {"app.py": "try:\n    import tomllib\nexcept ImportError:\n    print('old')\n"},
        "tomllib",
        "inside try",
    ),
    "import used in a quoted type hint": (
        {
            "app.py": """
            from typing import TYPE_CHECKING
            if TYPE_CHECKING:
                from decimal import Decimal
            def show(value: 'Decimal'):
                print(value)
            show(1)
            """
        },
        "Decimal",
        "appears in a string",
    ),
    "class found by a framework": (
        {"build.py": "from hatch import Hook\n\nclass MyHook(Hook):\n    pass\n"},
        "MyHook",
        "may find it by itself",
    ),
    "class registered by its base": (
        {
            "app.py": """
            found = []
            class Plugin:
                def __init_subclass__(cls):
                    found.append(cls)
            class Audio(Plugin):
                pass
            print(found)
            """
        },
        "Audio",
        "may register it",
    ),
    "class listed at runtime": (
        {
            "app.py": """
            class Plugin:
                pass
            class Audio(Plugin):
                pass
            print(Plugin.__subclasses__())
            """
        },
        "Audio",
        "__subclasses__()",
    ),
    "override of a builtin": (
        {
            "app.py": """
            class Safe(dict):
                def update(self, other):
                    pass
            print(Safe())
            """
        },
        "Safe.update",
        "base class dict",
    ),
    "side effect of a call": (
        {"app.py": "def main():\n    lock = open('x')\n\nmain()\n"},
        "main.lock",
        "side effects",
    ),
    "unpacking": (
        {"app.py": "def main(pair):\n    left, right = pair\n    print(left)\n\nmain((1, 2))\n"},
        "main.right",
        "unpacking",
    ),
    "attribute on another object": (
        {"app.py": "import socket\ns = socket.socket()\ns.verbose = True\n"},
        "verbose",
        "not `self`",
    ),
}


@pytest.mark.parametrize("name", TRAPS)
def test_trap_needs_review(dead_code, name):
    files, symbol, reason = TRAPS[name]
    finding = find(dead_code(files), symbol)
    assert finding.verdict is Verdict.REVIEW
    assert any(reason in doubt for doubt in finding.doubts), finding.doubts


def test_name_that_another_file_imports_needs_review(dead_code):
    files = {"app.py": "from ops import LIMIT\n", "ops.py": "LIMIT = 1\n"}
    (variable,) = [f for f in dead_code(files) if f.title == "unused variable"]
    assert variable.verdict is Verdict.REVIEW
    assert variable.doubts == ("imported at app.py:1, which would break",)


def test_unreachable_yield_needs_review(dead_code):
    findings = dead_code({"app.py": "def empty():\n    return\n    yield\n\nprint(empty())\n"})
    (finding,) = findings
    assert finding.verdict is Verdict.REVIEW
    assert "generator" in finding.doubts[0]


def test_unreachable_code_is_a_candidate(dead_code):
    findings = dead_code({"app.py": "def one():\n    return 1\n    print(2)\n\none()\n"})
    (finding,) = findings
    assert finding.verdict is Verdict.CANDIDATE


def test_public_names_are_only_doubted_in_library_mode(dead_code):
    files = {"lib.py": "def helper():\n    pass\n\ndef _hidden():\n    pass\n"}
    library = dead_code(files, is_app=False)
    assert verdict_of(library, "helper") is Verdict.REVIEW
    assert verdict_of(library, "_hidden") is Verdict.CANDIDATE
    assert verdict_of(dead_code(files), "helper") is Verdict.CANDIDATE


def test_known_base_class_without_the_method_raises_no_doubt(dead_code):
    code = """
    class Base:
        def run(self):
            pass
    class Child(Base):
        def _unused(self):
            pass
    Child().run()
    """
    assert verdict_of(dead_code({"app.py": code}), "Child._unused") is Verdict.CANDIDATE


def test_module_hooks_called_by_python_are_not_reported(dead_code):
    code = "def __getattr__(name):\n    raise AttributeError(name)\n"
    assert dead_code({"app.py": code}) == []


def test_dead_exception_is_a_candidate(dead_code):
    code = "class OldError(Exception):\n    pass\n"
    assert verdict_of(dead_code({"app.py": code}), "OldError") is Verdict.CANDIDATE


def test_parameters_are_never_candidates(dead_code):
    code = """
    class Guard:
        def __enter__(self):
            pass
        def __exit__(self, exc_type, exc, tb):
            pass
    def run(value, unused):
        return value
    with Guard():
        run(1, 2)
    """
    findings = dead_code({"app.py": code})
    assert [f.symbol for f in findings] == ["run.unused"]
    assert findings[0].verdict is Verdict.REVIEW


def test_code_used_only_by_tests_counts_as_used(dead_code):
    files = {
        "app.py": "def helper():\n    pass\n",
        "tests/test_app.py": "from app import helper\n\ndef test_it():\n    helper()\n",
    }
    assert dead_code(files) == []
