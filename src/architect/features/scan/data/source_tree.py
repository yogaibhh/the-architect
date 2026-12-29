"""Read a repository's files without importing or running any of them."""

from __future__ import annotations

import ast
import io
import os
import tokenize
import warnings
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from architect.core.git import GitState, git_files, git_state
from architect.features.scan.domain.models import Role, Skipped

_TEST_DIRS = {"test", "tests", "testing"}
_SUPPORT_DIRS = {"docs", "doc", "examples", "example", "benchmarks", "bench", "scripts", "misc"}
_IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
    "site-packages",
}
_CONFIG_SUFFIXES = {
    ".toml",
    ".cfg",
    ".ini",
    ".yaml",
    ".yml",
    ".json",
    ".html",
    ".jinja",
    ".j2",
    ".sh",
}
_DOC_SUFFIXES = {".md", ".rst"}
_HISTORY_STEMS = {"changelog", "changes", "history", "news", "authors"}
_MAX_TEXT_BYTES = 1_000_000


@dataclass(frozen=True)
class PythonFile:
    path: str
    text: str
    tree: ast.Module = field(repr=False, compare=False)
    role: Role

    @property
    def line_count(self) -> int:
        return self.text.count("\n") + (not self.text.endswith("\n"))


@dataclass(frozen=True)
class TextFile:
    path: str
    text: str
    is_doc: bool


@dataclass(frozen=True)
class SourceTree:
    root: Path
    git: GitState | None
    python: tuple[PythonFile, ...]
    texts: tuple[TextFile, ...]
    skipped: tuple[Skipped, ...]

    def with_role(self, role: Role) -> list[PythonFile]:
        return [f for f in self.python if f.role is role]


def role_of(path: str) -> Role:
    pure = PurePosixPath(path)
    folders = {part.lower() for part in pure.parts[:-1]}
    name = pure.name.lower()
    if folders & _TEST_DIRS or name == "conftest.py" or name.startswith("test_"):
        return Role.TEST
    if name.endswith("_test.py"):
        return Role.TEST
    return Role.SUPPORT if folders & _SUPPORT_DIRS else Role.SOURCE


def load_tree(root: Path) -> SourceTree:
    root = root.resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"{root} is not a folder")
    state = git_state(root)
    names = git_files(root) if state else _walk(root)
    python: list[PythonFile] = []
    texts: list[TextFile] = []
    skipped: list[Skipped] = []
    for name in names:
        file = root / name
        if not file.is_file() or not file.resolve().is_relative_to(root):
            continue
        if file.suffix == ".py":
            try:
                python.append(_read_python(file, name))
            except (SyntaxError, UnicodeDecodeError, ValueError, RecursionError) as exc:
                skipped.append(Skipped(name, f"not readable as Python: {_first_line(exc)}"))
        elif (text := _read_text(file, name)) is not None:
            texts.append(text)
    return SourceTree(root, state, tuple(python), tuple(texts), tuple(skipped))


def _walk(root: Path) -> list[str]:
    found: list[str] = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in _IGNORED_DIRS)
        found += [(Path(folder) / f).relative_to(root).as_posix() for f in sorted(files)]
    return found


def _read_python(file: Path, name: str) -> PythonFile:
    raw = file.read_bytes()
    encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
    text = io.TextIOWrapper(io.BytesIO(raw), encoding).read()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tree = ast.parse(text, filename=name)
    return PythonFile(name, text, tree, role_of(name))


def _read_text(file: Path, name: str) -> TextFile | None:
    suffix = file.suffix.lower()
    is_doc = suffix in _DOC_SUFFIXES
    if not is_doc and suffix not in _CONFIG_SUFFIXES:
        return None
    if file.stem.lower() in _HISTORY_STEMS or file.stat().st_size > _MAX_TEXT_BYTES:
        return None
    return TextFile(name, file.read_text(encoding="utf-8", errors="replace"), is_doc)


def _first_line(exc: Exception) -> str:
    return (str(exc) or type(exc).__name__).splitlines()[0]
