"""What the web gate knows about a page and about a change."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from architect.core.verdict import FileChange


class Mode(StrEnum):
    LIGHT = "light"
    DARK = "dark"


@dataclass(frozen=True)
class Place:
    """An element that Lighthouse complains about."""

    selector: str
    snippet: str
    text: str
    explanation: str = ""


@dataclass(frozen=True)
class Audit:
    id: str
    title: str
    places: tuple[Place, ...] = ()


@dataclass(frozen=True)
class AuditRun:
    """One Lighthouse run in one colour mode."""

    mode: Mode
    score: int
    failed: Mapping[str, Audit]


@dataclass(frozen=True)
class WebFinding:
    """One accessibility audit that fails, with every element it fails on."""

    id: str
    title: str
    modes: tuple[Mode, ...]
    places: tuple[Place, ...]
    kind: str = "accessibility"

    @property
    def symbol(self) -> str:
        return self.id


class ItemKind(StrEnum):
    TEXT = "text"
    CONTROL = "control"
    IMAGE = "image"


@dataclass(frozen=True)
class Item:
    """Something a visitor can see on the page."""

    kind: ItemKind
    key: str
    """Equal before and after, unless the content itself changed."""
    label: str
    region: str
    """`main`, `around` for headers, menus and footers, or `loose`."""
    box: tuple[float, float, float, float]
    """Left, top, width and height."""
    is_heading: bool = False
    size: float = 0
    contrast: float | None = None
    """Measured from the pixels behind the text. Only for text."""
    needed: float = 0

    @property
    def is_readable(self) -> bool:
        return self.contrast is None or self.contrast >= self.needed - 0.05


@dataclass(frozen=True)
class PageView:
    """The page at one width in one colour mode."""

    width: int
    mode: Mode
    items: tuple[Item, ...]
    """Only what is really visible and not covered by something else."""
    tree: tuple[str, ...]
    """What a screen reader finds, one entry per element."""
    mains: int
    """How many visible `<main>` landmarks there are."""

    @property
    def name(self) -> str:
        return f"{self.width}px {self.mode}"


@dataclass(frozen=True)
class Stop:
    """A place where the Tab key takes the visitor."""

    key: str
    label: str
    clear: float
    """Pixels that change by 3:1 or more when it gets focus, for each pixel of its edge."""
    faint: float
    """The same for every change that an eye could notice."""


@dataclass(frozen=True)
class Step:
    """One click on a fresh page, and what the page looks like after it."""

    key: str
    label: str
    is_filled: bool
    """Were the fields of the form filled in first?"""
    page: PageView | None
    """None when the click did not get through."""
    focus: str = ""
    """The key of the control that has the keyboard focus now."""
    focus_label: str = ""

    @property
    def name(self) -> str:
        start = "filling in the form and a click" if self.is_filled else "a click"
        return f"after {start} on `{self.label}`"


@dataclass(frozen=True)
class Usage:
    """What happens when somebody uses the page at one width in one colour mode."""

    name: str
    stops: tuple[Stop, ...]
    steps: tuple[Step, ...]
    untried: int = 0
    """Controls beyond the limit."""


@dataclass(frozen=True)
class Line:
    """One added or removed line. Lines where only spaces changed are left out."""

    path: str
    is_added: bool
    text: str


@dataclass(frozen=True)
class WebChange:
    finding: WebFinding
    files: tuple[FileChange, ...]
    lines: tuple[Line, ...]


@dataclass(frozen=True)
class TestReport:
    """What the repo's own tests say. `outcomes` is None when nothing can run them."""

    __test__ = False  # Not a test class, whatever its name suggests to pytest.

    outcomes: Mapping[str, str] | None
    problem: str = ""

    @property
    def passing(self) -> set[str]:
        return {name for name, outcome in (self.outcomes or {}).items() if outcome == "passed"}


@dataclass(frozen=True)
class WebBaseline:
    """How the app behaved before the change."""

    runs: tuple[AuditRun, ...]
    views: tuple[tuple[PageView, ...], ...]
    """The same views taken more than once, to notice content that changes by itself."""
    tests: tuple[TestReport, ...]
    lint_passed: bool | None
    """None when the repo has no lint script."""
    usages: tuple[tuple[Usage, ...], ...] = ()
    """Also taken more than once."""
    texts: Mapping[str, str] = field(default_factory=dict)
    """Path -> text of the files a patch may change, and of DESIGN.md."""
