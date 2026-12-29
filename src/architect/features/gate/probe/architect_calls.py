"""Call functions with prepared inputs and write down exactly what each call did.

An audit hook stops every call that would reach outside the process, such as deleting a file
or starting a program. The inputs are random, so letting that happen could be harmful.
"""

import ast
import contextlib
import hashlib
import importlib
import io
import itertools
import json
import os
import random
import sys
import threading
import types

SECONDS_PER_FUNCTION = 10
_ALLOWED = {
    "builtins.id", "compile", "exec", "import", "marshal.loads", "object.__getattr__",
    "object.__setattr__", "object.__delattr__", "sys._getframe", "sys._getframemodulename",
    "code.__new__", "function.__new__", "os.listdir", "os.scandir", "array.__new__",
    "sys.unraisablehook", "sys.excepthook", "gc.get_objects", "time.sleep",
}  # fmt: skip


class Blocked(BaseException):
    """Not an Exception, so the tested code is unlikely to swallow it."""


_watching = False
_blocked = None


def _hook(event, args):
    global _blocked
    if not _watching or event in _ALLOWED:
        return
    if event == "open" and not (args[2] or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
        return
    _blocked = event
    raise Blocked(event)


def canon(value, depth=0):
    """Write a value as text so that equal values from two processes give equal text."""
    kind = type(value)
    if kind is int and abs(value) >= 1 << 64:
        return hex(value)
    if value is None or kind in (bool, int, float, str, bytes, complex):
        return repr(value)
    if depth > 6:
        return "..."
    return _canon_group(value, kind, depth + 1) or _canon_object(value, kind, depth + 1)


def _canon_group(value, kind, depth):
    if kind in (list, tuple):
        return f"{kind.__name__}[{', '.join(canon(v, depth) for v in value)}]"
    if kind in (set, frozenset):
        return f"{kind.__name__}{{{', '.join(sorted(canon(v, depth) for v in value))}}}"
    if isinstance(value, dict):
        pairs = (f"{canon(k, depth)}: {canon(v, depth)}" for k, v in value.items())
        return f"{kind.__qualname__}{{{', '.join(pairs)}}}"
    if hasattr(value, "__next__"):
        return f"iterator[{', '.join(canon(v, depth) for v in itertools.islice(value, 50))}]"
    return None


def _canon_object(value, kind, depth):
    if isinstance(value, (type, types.FunctionType, types.BuiltinFunctionType, types.ModuleType)):
        return f"<{kind.__name__} {getattr(value, '__name__', '?')}>"
    if kind.__repr__ is not object.__repr__:
        return f"{kind.__qualname__} {value!r}"
    state = getattr(value, "__dict__", None)
    return f"{kind.__qualname__}({canon(state, depth)})" if state else f"OPAQUE {kind.__qualname__}"


def call(function, text):
    args, kwargs = ast.literal_eval(text)
    random.seed(0)
    printed = io.StringIO()
    try:
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
            outcome = "returned " + canon(function(*args, **kwargs))
    except Exception as exc:
        outcome = f"raised {type(exc).__name__}"
    except SystemExit as exc:
        outcome = f"exited {exc.code!r}"
    left = canon((args, kwargs))
    if left != canon(ast.literal_eval(text)):
        outcome += f" and changed its input to {left}"
    if printed.getvalue():
        outcome += f" and printed {printed.getvalue()!r}"
    if len(outcome) > 2000:
        outcome = outcome[:300] + "... " + hashlib.sha256(outcome.encode()).hexdigest()
    return outcome


def find(module, name):
    target = importlib.import_module(module)
    for part in name.split("."):
        target = getattr(target, part)
    return target


def main():
    global _watching, _blocked
    with open(os.environ["ARCHITECT_JOB"], encoding="utf-8") as file:
        jobs = json.load(file)
    out = open(os.environ["ARCHITECT_OUT"], "a", encoding="utf-8", buffering=1)  # noqa: SIM115

    def write(row):
        global _watching
        _watching = False
        out.write(json.dumps(row) + "\n")
        out.flush()

    def give_up(key):
        write({"key": key, "problem": f"did not finish within {SECONDS_PER_FUNCTION} seconds"})
        os._exit(0)

    sys.addaudithook(_hook)
    for job in jobs:
        key, results, _blocked = job["key"], [], None
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                function = find(job["module"], job["name"])
        except BaseException as exc:
            write({"key": key, "problem": f"cannot be loaded: {type(exc).__name__}"})
            continue
        timer = threading.Timer(SECONDS_PER_FUNCTION, give_up, [key])
        timer.daemon = True
        timer.start()
        try:
            _watching = True
            for text in job["inputs"]:
                results.append(call(function, text))
                if _blocked:
                    break
        except Blocked:
            pass
        finally:
            _watching = False
            timer.cancel()
        if _blocked:
            write({"key": key, "problem": f"reaches outside the process ({_blocked})"})
        else:
            write({"key": key, "results": results})


main()
