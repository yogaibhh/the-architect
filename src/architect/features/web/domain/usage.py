"""W7: does the page still work the same with a keyboard, and after a click?"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import replace

from architect.core.verdict import CheckResult, Outcome
from architect.features.web.domain.content import always, lost_parts, match_names, new_parts
from architect.features.web.domain.goal import harder_to_read
from architect.features.web.domain.models import Step, Stop, Usage
from architect.features.web.domain.reasons import by_view

CODE, NAME = "W7", "In use"
_VISIBLE = 0.5
"""Half of a line of one pixel around the control. Less than that is easy to miss."""

Found = Iterator[tuple[Outcome, str]]


def check_usage(
    audit: str, before: Sequence[tuple[Usage, ...]], after: tuple[Usage, ...]
) -> CheckResult:
    found: dict[Outcome, dict[str, list[str]]] = {
        Outcome.REJECTED: {},
        Outcome.NEEDS_DECISION: {},
    }
    for index, new in enumerate(after):
        old = [usages[index] for usages in before]
        new = _with_old_keys(audit, old[0], new)
        for outcome, what in (*_compare_stops(old, new), *_compare_steps(audit, old, new)):
            places = found[outcome].setdefault(what, [])
            if new.name not in places:
                places.append(new.name)
    for outcome, problems in found.items():
        if problems:
            return CheckResult(CODE, NAME, outcome, tuple(by_view(problems, len(after))))
    stops = max(len(usage.stops) for usage in after)
    steps = max(len(usage.steps) for usage in after)
    if not stops and not steps:
        return CheckResult(CODE, NAME, Outcome.NOT_NEEDED, ("there is nothing to use",))
    note = f"{stops} stops of the Tab key and {steps} clicks give the same in {len(after)} views"
    untried = max(usage.untried for usage in after)
    more = (f"{untried} more controls were not tried",) if untried else ()
    return CheckResult(CODE, NAME, Outcome.PASSED, (note, *more))


def _with_old_keys(audit: str, old: Usage, new: Usage) -> Usage:
    stops = match_names(audit, (s.key for s in old.stops), (s.key for s in new.stops))
    steps = match_names(audit, (s.key for s in old.steps), (s.key for s in new.steps))
    return replace(
        new,
        stops=tuple(replace(s, key=stops.get(s.key, s.key)) for s in new.stops),
        steps=tuple(
            replace(s, key=steps.get(s.key, s.key), focus=stops.get(s.focus, s.focus))
            for s in new.steps
        ),
    )


def _compare_stops(old: Sequence[Usage], new: Usage) -> Found:
    route = [stop.key for stop in new.stops]
    gone = always(Counter(stop.key for stop in usage.stops) for usage in old) - Counter(route)
    labels = {stop.key: stop.label for stop in old[0].stops}
    for key in gone:
        yield Outcome.REJECTED, f"the Tab key no longer reaches `{labels[key]}`"
    routes = [[stop.key for stop in usage.stops] for usage in old]
    if not gone and routes[0] == routes[-1] != route:
        yield Outcome.NEEDS_DECISION, "the Tab key takes another route"
    for key, now in _single(new).items():
        was = [stops[key] for usage in old if key in (stops := _single(usage))]
        if len(was) == len(old):
            yield from _compare_focus(was, now)


def _compare_focus(was: Sequence[Stop], now: Stop) -> Found:
    clear, faint = min(stop.clear for stop in was), min(stop.faint for stop in was)
    if faint >= _VISIBLE > now.faint:
        yield Outcome.REJECTED, f"nothing shows that `{now.label}` has the keyboard focus"
    elif clear >= _VISIBLE > now.clear:
        yield Outcome.REJECTED, f"it is hard to see that `{now.label}` has the keyboard focus"
    elif clear >= _VISIBLE and now.clear < clear / 2:
        what = f"the keyboard focus on `{now.label}` is less than half as strong"
        yield Outcome.NEEDS_DECISION, what


def _compare_steps(audit: str, old: Sequence[Usage], new: Usage) -> Found:
    now = {step.key: step for step in new.steps}
    for first in old[0].steps:
        same = [step for usage in old for step in usage.steps if step.key == first.key]
        pages = [step.page for step in same if step.page]
        if len(pages) < len(old):
            continue  # It did not work every time before the change either.
        step = now.get(first.key)
        if step is None or step.page is None:
            yield Outcome.REJECTED, f"`{first.label}` can no longer be clicked"
            continue
        for what in lost_parts(audit, pages, step.page):
            yield Outcome.REJECTED, f"{what} is gone {step.name}"
        yield from _compare_text(pages, step)
        if first.focus and {s.focus for s in same} == {first.focus} and step.focus != first.focus:
            what = f"the keyboard focus no longer goes to `{first.focus_label}`"
            yield Outcome.REJECTED, f"{what} {step.name}"
        for what in new_parts(pages, step.page):
            yield Outcome.NEEDS_DECISION, f"{what} is new {step.name}"


def _compare_text(pages: Sequence, step: Step) -> Found:
    problems = [harder_to_read((page,), (step.page,)) for page in pages]
    for what in problems[0]:
        if all(what in others for others in problems):
            without_view = what.replace(f" at {step.page.name}", "")
            yield Outcome.REJECTED, f"{without_view}, {step.name}"


def _single(usage: Usage) -> dict[str, Stop]:
    """Only controls that occur once, because equal ones cannot be told apart."""
    keys = Counter(stop.key for stop in usage.stops)
    return {stop.key: stop for stop in usage.stops if keys[stop.key] == 1}
