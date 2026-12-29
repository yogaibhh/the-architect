"""Find the browser that is already on this computer."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from architect.core.process import ToolError

_WINDOWS = ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")
_MAC = ("Google Chrome.app/Contents/MacOS/Google Chrome",)
_MAC += ("Microsoft Edge.app/Contents/MacOS/Microsoft Edge",)
_LINUX = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge")


def find_browser() -> Path:
    if given := os.environ.get("CHROME_PATH"):
        return Path(given)
    roots = [os.environ.get(n) for n in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
    choices = [Path(root) / name for name in _WINDOWS for root in roots if root]
    choices += [Path("/Applications") / name for name in _MAC]
    choices += [Path(found) for name in _LINUX if (found := shutil.which(name))]
    for choice in choices:
        if choice.is_file():
            return choice
    raise ToolError("Chrome or Edge is needed. Set CHROME_PATH if it is in an unusual place.")
