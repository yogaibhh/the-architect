"""Open the page in a real browser and write down what is on it."""

from __future__ import annotations

import base64
from pathlib import Path

from playwright.sync_api import Browser, Error, Page, Route, sync_playwright

from architect.core.process import ToolError
from architect.features.web.data.browser import find_browser
from architect.features.web.domain.models import Item, ItemKind, Mode, PageView

SIZES = ((1366, 768), (390, 844))
"""The same two screens that web-preflight asks agents to check."""

_PROBES = Path(__file__).resolve().parent.parent / "probe"
_STILL = "*, *::before, *::after { transition: none !important; animation-duration: 0s !important; "
_STILL += "animation-delay: 0s !important; caret-color: transparent !important; }"
_NO_TEXT = "*, *::before, *::after { color: transparent !important; text-shadow: none !important; "
_NO_TEXT += "-webkit-text-fill-color: transparent !important; }"


def read_views(url: str) -> tuple[PageView, ...]:
    """Read the page at every screen size, in light and in dark mode."""
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=str(find_browser()))
            try:
                return tuple(_read(browser, url, size, mode) for size in SIZES for mode in Mode)
            finally:
                browser.close()
    except Error as exc:
        raise ToolError(f"the page could not be read: {exc.message.splitlines()[0]}") from exc


def _read(browser: Browser, url: str, size: tuple[int, int], mode: Mode) -> PageView:
    context = browser.new_context(
        viewport={"width": size[0], "height": size[1]},
        color_scheme=mode.value,
        reduced_motion="reduce",
        service_workers="block",
    )
    try:
        # The app must not reach other computers while the gate looks at it.
        context.route(lambda address: not address.startswith((url, "data:", "blob:")), _refuse)
        page = context.new_page()
        page.goto(url, wait_until="load")
        page.add_style_tag(content=_STILL)
        page.evaluate("() => document.fonts.ready.then(() => true)")
        page.wait_for_timeout(300)
        found = page.evaluate(_script("read_page.js"))
        tree = page.locator("body").aria_snapshot()
        texts = [item for item in found["items"] if item["kind"] == ItemKind.TEXT]
        for item, contrast in zip(texts, _contrasts(page, browser, texts), strict=True):
            item["contrast"] = contrast
        items = tuple(_item(raw) for raw in found["items"])
        return PageView(size[0], mode, items, read_tree(tree), found["mains"])
    finally:
        context.close()


def _contrasts(page: Page, browser: Browser, texts: list[dict]) -> list[float | None]:
    page.add_style_tag(content=_NO_TEXT)
    picture = base64.b64encode(page.screenshot(full_page=True)).decode("ascii")
    empty = browser.new_page()  # Without the app's own security rules, which can block this.
    try:
        wanted = [{"color": t["color"], "lines": t["lines"]} for t in texts]
        return empty.evaluate(_script("measure_contrast.js"), {"picture": picture, "texts": wanted})
    finally:
        empty.close()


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


def _refuse(route: Route) -> None:
    route.abort()


def _script(name: str) -> str:
    return (_PROBES / name).read_text(encoding="utf-8")
