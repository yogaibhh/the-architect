"""Use the page in a real browser: press Tab, click every button, send every form."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import partial

from playwright.sync_api import Browser, Error, Page
from playwright.sync_api import TimeoutError as TooSlow

from architect.features.web.data.page_reader import (
    STILL,
    VIEWS,
    measure,
    open_browser,
    open_page,
    read_page,
    script,
    take_picture,
)
from architect.features.web.domain.models import Mode, Step, Stop, Usage

MOST_STOPS = 80
MOST_STEPS = 25

_CLICKABLE = "button, summary, [role=button], [role=tab], [role=switch], input[type=submit], "
_CLICKABLE += "input[type=button], input[type=reset], input[type=checkbox], input[type=radio]"
_FIELDS = "input, textarea"
_CLICK_TIME = 3000


def read_usage(url: str) -> tuple[Usage, ...]:
    """Use the page at every screen size, in light and in dark mode."""
    with ThreadPoolExecutor(len(VIEWS)) as pool:
        return tuple(pool.map(lambda view: _use(url, *view), VIEWS))


def _use(url: str, width: int, height: int, mode: Mode) -> Usage:
    with open_browser() as browser:
        with open_page(browser, url, width, height, mode) as page:
            selectors = {"clickable": _CLICKABLE, "fields": _FIELDS}
            wanted = page.evaluate(script("list_steps.js"), selectors)
            stops = _press_tab(page, browser)
        steps = []
        for raw in wanted[:MOST_STEPS]:
            with open_page(browser, url, width, height, mode) as page:
                steps.append(_click(page, browser, raw, width, mode))
    untried = max(0, len(wanted) - MOST_STEPS)
    return Usage(f"{width}px {mode}", stops, tuple(steps), untried)


def _press_tab(page: Page, browser: Browser) -> tuple[Stop, ...]:
    """Walk through the page and look at each stop with and without the focus."""
    seen = page.evaluate_handle("() => new Set()")
    found, pictures = [], []
    for _ in range(MOST_STOPS):
        page.keyboard.press("Tab")
        stop = page.evaluate(script("read_focus.js"), seen)
        if stop is None:
            break
        found.append(stop)
        if stop["clip"]:
            focused = take_picture(page, clip=stop["clip"])
            page.evaluate(script("leave_focus.js"))  # The next Tab still goes on from here.
            resting = take_picture(page, clip=stop["clip"])
            pictures.append({"focused": focused, "resting": resting, "edge": stop["edge"]})
    changes = iter(measure(browser, "measure_focus.js", pictures))
    nothing = {"clear": 0, "faint": 0}
    return tuple(
        Stop(s["key"], s["label"], **(next(changes) if s["clip"] else nothing)) for s in found
    )


def _click(page: Page, browser: Browser, raw: dict, width: int, mode: Mode) -> Step:
    step = partial(Step, raw["key"], raw["label"], bool(raw["values"]))
    said: list[str] = []

    def answer(dialog) -> None:
        said.append(f"message box: {dialog.message}")
        dialog.dismiss()

    page.on("dialog", answer)
    try:
        for field in raw["values"]:
            target = page.locator(_FIELDS).nth(field["index"])
            target.fill(field["value"], timeout=_CLICK_TIME)
        page.locator(_CLICKABLE).nth(raw["index"]).click(timeout=_CLICK_TIME)
    except TooSlow:
        return step(None)  # Something covers it, or it keeps moving.
    _settle(page)
    focus = page.evaluate(script("name_focus.js"))
    return step(read_page(page, browser, width, mode, tuple(said)), **focus)


def _settle(page: Page) -> None:
    """Wait for what the click started. It may even have loaded another page."""
    for is_last in (False, False, True):
        try:
            page.wait_for_load_state("load")
            page.add_style_tag(content=STILL)
            page.evaluate(script("settle.js"))
            return
        except Error:
            if is_last:
                raise
            page.wait_for_timeout(200)
