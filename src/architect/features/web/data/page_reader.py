"""Open the page in a real browser and write down what is on it."""

from __future__ import annotations

import base64
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from pathlib import Path

from playwright.sync_api import Browser, Error, Page, Request, Route, sync_playwright

from architect.core.process import ToolError
from architect.features.web.data.browser import find_browser
from architect.features.web.domain.models import Item, ItemKind, Mode, PageView

SIZES = ((1366, 768), (390, 844))
"""The same two screens that web-preflight asks agents to check."""
VIEWS = tuple((width, height, mode) for width, height in SIZES for mode in Mode)

_PROBES = Path(__file__).resolve().parent.parent / "probe"
STILL = "*, *::before, *::after { transition: none !important; animation-duration: 0s !important; "
STILL += "animation-delay: 0s !important; caret-color: transparent !important; }"
_NO_TEXT = "*, *::before, *::after { color: transparent !important; text-shadow: none !important; "
_NO_TEXT += "-webkit-text-fill-color: transparent !important; }"


def read_views(url: str) -> tuple[PageView, ...]:
    """Read the page at every screen size, in light and in dark mode."""
    views = []
    with open_browser() as browser:
        for width, height, mode in VIEWS:
            with open_page(browser, url, width, height, mode) as page:
                views.append(read_page(page, browser, width, mode))
    return tuple(views)


@contextmanager
def open_browser() -> Iterator[Browser]:
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=str(find_browser()))
            browser.new_page()  # Stays empty, for `measure`.
            try:
                yield browser
            finally:
                browser.close()
    except Error as exc:
        raise ToolError(f"the page could not be read: {exc.message.splitlines()[0]}") from exc


@contextmanager
def open_page(browser: Browser, url: str, width: int, height: int, mode: Mode) -> Iterator[Page]:
    """A fresh page that remembers nothing of earlier visits."""
    context = browser.new_context(
        viewport={"width": width, "height": height},
        color_scheme=mode.value,
        reduced_motion="reduce",
        service_workers="block",
    )
    try:
        # The app must not reach other computers while the gate looks at it.
        context.route(lambda address: not address.startswith((url, "data:", "blob:")), _refuse)
        page = context.new_page()
        lost: list[str] = []
        page.on("requestfailed", lambda request: lost.extend(_refused(request, url)))
        page.goto(url, wait_until="load")
        page.add_style_tag(content=STILL)
        page.evaluate("() => document.fonts.ready.then(() => true)")
        page.wait_for_timeout(300)
        yield page
        if lost:  # A half finished page would look like a broken patch, or hide one.
            raise ToolError(f"the page did not load completely, {lost[0]} is missing")
    finally:
        context.close()


def read_page(
    page: Page, browser: Browser, width: int, mode: Mode, notes: tuple[str, ...] = ()
) -> PageView:
    """Write down what the page shows now. `notes` join what a screen reader finds."""
    found = page.evaluate(script("read_page.js"))
    tree = page.locator("body").aria_snapshot()
    texts = [item for item in found["items"] if item["kind"] == ItemKind.TEXT]
    for item, contrast in zip(texts, _contrasts(page, browser, texts), strict=True):
        item["contrast"] = contrast
    items = tuple(_item(raw) for raw in found["items"])
    return PageView(width, mode, items, read_tree(tree) + notes, found["mains"])


def _contrasts(page: Page, browser: Browser, texts: list[dict]) -> list[float | None]:
    page.add_style_tag(content=_NO_TEXT)
    wanted = [{"color": t["color"], "lines": t["lines"]} for t in texts]
    values = {"picture": take_picture(page, full_page=True), "texts": wanted}
    return measure(browser, "measure_contrast.js", values)


def take_picture(page: Page, **options) -> str:
    return base64.b64encode(page.screenshot(**options)).decode("ascii")


def measure(browser: Browser, name: str, values):
    """Look at pictures on an empty page, because the app's own security rules can block this."""
    empty = browser.contexts[0].pages[0]
    return empty.evaluate(script(name), values)


@cache
def script(name: str) -> str:
    common, probe = ((_PROBES / n).read_text(encoding="utf-8") for n in ("common.js", name))
    return f"(input) => {{\n{common}\nconst probe =\n{probe}\nreturn probe(input);\n}}"


def read_tree(snapshot: str) -> tuple[str, ...]:
    """One entry per element, without its depth, so a new wrapper changes nothing else."""
    entries = []
    for line in snapshot.splitlines():
        entry = line.strip().removeprefix("- ").strip()
        if len(entry) > 1 and entry[0] == entry[-1] == "'":
            entry = entry[1:-1]
        if entry := entry.removesuffix(":").removesuffix("'").removeprefix("'"):
            entries.append(entry)
    return tuple(entries)


def _item(raw: dict) -> Item:
    size, contrast = raw.get("size", 0), raw.get("contrast")
    is_large = size >= 24 or (size >= 18.66 and raw.get("weight", 400) >= 700)
    return Item(
        kind=ItemKind(raw["kind"]),
        key=raw["key"],
        label=raw["label"],
        region=raw["region"],
        box=tuple(raw["box"]),
        is_heading=raw["is_heading"],
        size=size,
        contrast=round(contrast, 2) if contrast is not None else None,
        needed=3 if is_large else 4.5,
    )


def _refused(request: Request, url: str) -> list[str]:
    is_own = request.url.startswith(url) and "ERR_CONNECTION" in (request.failure or "")
    return [request.url.removeprefix(url) or "the start page"] if is_own else []


def _refuse(route: Route) -> None:
    route.abort()
