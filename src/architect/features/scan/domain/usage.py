"""Second proof for dead code: ways a name can be used without being written as a name."""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

_WORD = re.compile(r"[^\W\d]\w*")
_DOC_NAME = re.compile(r"`{1,2}[^`\n]*`{1,2}|\w+\(|\.\w+|\w*_\w+")
_LOOKUPS = {"getattr", "hasattr", "setattr", "delattr", "attrgetter", "methodcaller"}
_REFLECTION = {"vars", "globals", "locals", "dir", "getmembers"}


@dataclass
class UsageIndex:
    strings: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    """Name -> places where it appears inside a string."""
    patterns: list[tuple[re.Pattern[str], str]] = field(default_factory=list)
    """Names built at runtime, such as f"visit_{kind}"."""
    computed: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    """Module stem -> places that look up any of its names at runtime."""
    texts: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    """Name -> places in config files and documentation."""
    imports: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    """Name -> import statements that would break if the name were removed."""

    def add_python(self, path: str, tree: ast.Module) -> None:
        docstrings = {id(node) for node in _docstrings(tree)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if id(node) not in docstrings:
                    self._add_string(node.value, f"{path}:{node.lineno}")
            elif isinstance(node, ast.Call):
                self._add_call(path, node)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    self.imports[alias.name].append(f"{path}:{node.lineno}")
            elif isinstance(node, ast.Attribute) and node.attr == "__dict__":
                self._add_target(path, node.value, node.lineno)

    def add_text(self, path: str, text: str, is_doc: bool) -> None:
        for number, line in enumerate(text.splitlines(), 1):
            words: Iterable[str] = _WORD.findall(line)
            if is_doc:
                words = [w for part in _DOC_NAME.findall(line) for w in _WORD.findall(part)]
            for word in set(words):
                self.texts[word].append(f"{path}:{number}")

    def doubts_for(self, name: str, module_stem: str, *, is_import: bool = False) -> list[str]:
        """Reasons to believe `name`, defined in `module_stem`, is used dynamically."""
        doubts = []
        if not is_import and (places := self.imports.get(name)):
            doubts.append(f"imported at {_some(places)}, which would break")
        if places := self.strings.get(name):
            doubts.append(f"name appears in a string at {_some(places)}")
        for pattern, place in self.patterns:
            if pattern.fullmatch(name):
                doubts.append(f"matches a name built at runtime at {place}")
                break
        if places := self.computed.get(module_stem):
            doubts.append(f"this module's names are looked up at runtime at {_some(places)}")
        if places := self.texts.get(name):
            doubts.append(f"mentioned in {_some(places)}")
        return doubts

    def _add_string(self, value: str, place: str) -> None:
        if len(value) > 2000:
            return
        words = set(_WORD.findall(value))
        if any(c.isspace() for c in value) and not _is_name_list(value):
            # Prose: only words that can hardly be anything but identifiers.
            words = {w for w in words if "_" in w.strip("_") or re.search(r"[a-z][A-Z]", w)}
        for word in words:
            self.strings[word].append(place)

    def _add_call(self, path: str, call: ast.Call) -> None:
        name = _called_name(call)
        if name in _REFLECTION:
            self._add_target(path, call.args[0] if call.args else None, call.lineno)
        elif name in _LOOKUPS:
            is_factory = name in {"attrgetter", "methodcaller"}
            position = 0 if is_factory else 1
            if len(call.args) > position:
                target = None if is_factory else call.args[0]
                self._add_lookup(path, call.args[position], target, call.lineno)

    def _add_lookup(self, path: str, key: ast.expr, target: ast.expr | None, line: int) -> None:
        if isinstance(key, ast.Constant):
            return  # Already covered as a plain string.
        pattern = _name_pattern(key)
        if pattern is None:
            self._add_target(path, target, line)
        else:
            self.patterns.append((pattern, f"{path}:{line}"))

    def _add_target(self, path: str, target: ast.expr | None, line: int) -> None:
        place = f"{path}:{line}"
        self.computed[module_stem(path)].append(place)
        last = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", None)
        if last and last != module_stem(path):
            self.computed[last].append(place)


def module_stem(path: str) -> str:
    parts = path.removesuffix(".py").split("/")
    return parts[-2] if parts[-1] == "__init__" and len(parts) > 1 else parts[-1]


def _docstrings(tree: ast.Module) -> Iterator[ast.expr]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                yield first.value


def _is_name_list(value: str) -> bool:
    """True for "x y" or "x, y", the way namedtuple fields are written."""
    words = value.replace(",", " ").split()
    return 0 < len(words) <= 8 and all(w.isidentifier() and w.islower() for w in words)


def _called_name(call: ast.Call) -> str | None:
    func = call.func
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)


def _name_pattern(key: ast.expr) -> re.Pattern[str] | None:
    """Turn f"do_{x}", "do_" + x or "do_%s" % x into a pattern. None if nothing is fixed."""
    parts = _fixed_parts(key)
    if not any(len(p.strip("_")) >= 2 for p in parts if p is not None):
        return None
    return re.compile("".join(r"\w*" if p is None else re.escape(p) for p in parts))


def _fixed_parts(key: ast.expr) -> list[str | None]:
    if isinstance(key, ast.Constant) and isinstance(key.value, str):
        return [key.value]
    if isinstance(key, ast.JoinedStr):
        return [part for value in key.values for part in _fixed_parts(value)]
    if isinstance(key, ast.BinOp) and isinstance(key.op, ast.Add):
        return _fixed_parts(key.left) + _fixed_parts(key.right)
    if isinstance(key, ast.BinOp) and isinstance(key.op, ast.Mod):
        return _split_template(key.left, r"%\w")
    if isinstance(key, ast.Call) and _called_name(key) == "format":
        return _split_template(key.func.value, r"\{[^}]*\}")  # type: ignore[attr-defined]
    return [None]


def _split_template(node: ast.expr, hole: str) -> list[str | None]:
    if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
        return [None]
    pieces: list[str | None] = []
    for index, text in enumerate(re.split(hole, node.value)):
        pieces += [text] if index == 0 else [None, text]
    return pieces


def _some(places: list[str], limit: int = 2) -> str:
    unique = list(dict.fromkeys(places))
    extra = len(unique) - limit
    return ", ".join(unique[:limit]) + (f" and {extra} more" if extra > 0 else "")
