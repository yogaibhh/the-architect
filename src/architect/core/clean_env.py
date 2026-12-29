"""An environment for running other people's code, without this user's tokens and settings."""

from __future__ import annotations

import os
from pathlib import Path

_PASSED_ON = ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "LANG", "LC_ALL")
_PASSED_ON += ("NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")


def clean_environment(scratch: Path) -> dict[str, str]:
    """Only harmless variables, and a private home and temporary folder inside `scratch`."""
    home, temp = scratch / "home", scratch / "tmp"
    home.mkdir(exist_ok=True)
    temp.mkdir(exist_ok=True)
    env = {name: os.environ[name] for name in _PASSED_ON if name in os.environ}
    env |= dict.fromkeys(("TEMP", "TMP", "TMPDIR"), str(temp))
    env |= dict.fromkeys(("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"), str(home))
    return env
