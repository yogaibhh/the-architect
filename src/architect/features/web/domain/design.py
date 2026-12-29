"""W6: does it still look like the same design? Never rejects, it only asks a person."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from architect.core.verdict import CheckResult, Outcome
from architect.features.web.domain.models import Item, PageView, WebChange

CODE, NAME = "W6", "Design"
GUIDE = "DESIGN.md"
_MOVED = 8
_RESIZED = 0.1

_COLOR = re.compile(
    r"#[0-9a-f]{3,8}\b|\b(?:rgb|hsl|hwb|lab|lch|oklab|oklch|color)a?\([^()]*\)", re.IGNORECASE
)


def check_design(
    change: WebChange,
    texts: Mapping[str, str],
    before: Sequence[tuple[PageView, ...]],
    after: tuple[PageView, ...],
) -> CheckResult:
    reasons = _new_colors(change, texts)
    reasons += _changed_looks(before, after)
    if reasons:
        return CheckResult(CODE, NAME, Outcome.NEEDS_DECISION, tuple(reasons[:4]))
    note = "same layout and text sizes" + (", no new colours" if GUIDE in texts else "")
    return CheckResult(CODE, NAME, Outcome.PASSED, (note,))


def _new_colors(change: WebChange, texts: Mapping[str, str]) -> list[str]:
    """Without a design guide there is no rule that a new colour could break."""
    if GUIDE not in texts:
        return []
    known = {_plain(color) for text in texts.values() for color in _COLOR.findall(text)}
    added = [c for line in change.lines if line.is_added for c in _COLOR.findall(line.text)]
    new = dict.fromkeys(color for color in added if _plain(color) not in known)
    return [f"`{color}` is a new colour that {GUIDE} does not have" for color in new]


def _changed_looks(
    before: Sequence[tuple[PageView, ...]], after: tuple[PageView, ...]
) -> list[str]:
    found: dict[str, str] = {}
    for old, again, new in zip(before[0], before[-1], after, strict=True):
        was, still, now = _single(old), _single(again), _single(new)
        for key in was.keys() & still.keys() & now.keys():
            if _difference(was[key], still[key]):
                continue  # It moves by itself.
            if what := _difference(was[key], now[key]):
                found.setdefault(f"{was[key].kind} `{was[key].label}` {what}", new.name)
    if not found:
        return []
    (first, view), *others = sorted(found.items())
    more = f", and {len(others)} more changes like this" if others else ""
    return [f"{first} at {view}{more}"]


def _difference(old: Item, new: Item) -> str | None:
    if old.size and abs(new.size / old.size - 1) > _RESIZED:
        return f"went from {old.size:g} to {new.size:g} pixels"
    if any(abs(a - b) > _MOVED for a, b in zip(old.box, new.box, strict=True)):
        return "moved or changed size"
    return None


def _single(view: PageView) -> dict[tuple[str, str], Item]:
    """Only parts that occur once, because equal ones cannot be told apart."""
    names = [(item.kind, item.key) for item in view.items]
    return {n: i for n, i in zip(names, view.items, strict=True) if names.count(n) == 1}


def _plain(color: str) -> str:
    text = re.sub(r"\s+", "", color.lower())
    if re.fullmatch(r"#[0-9a-f]{3,4}", text):
        return "#" + "".join(c * 2 for c in text[1:])
    return text
