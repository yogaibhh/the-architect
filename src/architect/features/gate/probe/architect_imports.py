"""Import modules, report which ones fail, and see who else knows a class member."""

import contextlib
import importlib
import io
import json
import os
import sys

failed = {}
for name in json.loads(os.environ["ARCHITECT_MODULES"]):
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            importlib.import_module(name)
    except KeyboardInterrupt:
        raise
    except BaseException as exc:
        failed[name] = f"{type(exc).__name__}: {exc}"[:300]


IGNORED = {"__annotations__", "__slots__", "__static_attributes__"}


def mentions(value, name):
    if not isinstance(value, (dict, list, tuple, set, frozenset)):
        return False
    rows = (item if isinstance(item, tuple) else (item,) for item in value)
    return any(isinstance(part, str) and part == name for row in rows for part in row)


def other_use(module, owner, name):
    """Say who else uses the name: a parent class, or a list that the class keeps."""
    target = sys.modules.get(module)
    for part in owner.split("."):
        target = getattr(target, part, None)
    family = getattr(target, "__mro__", ())
    if any(name in vars(base) for base in family[1:]):
        return "replaces a value of a parent class"
    for base in family[:-1]:
        for key, value in list(vars(base).items()):
            if key not in IGNORED and mentions(value, name):
                return f"is listed in `{base.__name__}.{key}`"
    return None


members = json.loads(os.environ["ARCHITECT_MEMBERS"])
used = [
    f"`{owner}.{name}` {use}" for m, owner, name in members if (use := other_use(m, owner, name))
]
files = {
    name: getattr(module, "__file__", None) or ""
    for name, module in list(sys.modules.items())
    if isinstance(getattr(module, "__file__", None), str)
}
with open(os.environ["ARCHITECT_OUT"], "w", encoding="utf-8") as file:
    json.dump({"failed": failed, "modules": files, "used": used}, file)
