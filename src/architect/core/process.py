"""Run helper programs without a shell, with a time limit that also stops their children."""

from __future__ import annotations

import os
import signal
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path


class ToolError(RuntimeError):
    """A helper program could not finish, so its result is unknown."""


class ToolTimeout(ToolError):
    """A helper program ran longer than allowed and was stopped."""


@dataclass(frozen=True)
class Completed:
    code: int
    out: str
    err: str


def run(
    args: Sequence[str], cwd: Path, timeout: float = 120, env: Mapping[str, str] | None = None
) -> Completed:
    """Run a program to its end, whatever its exit code. Raise ToolTimeout if it takes too long."""
    # Files instead of pipes: a leftover grandchild would keep a pipe open and block us forever.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            process = subprocess.Popen(
                list(args),
                cwd=cwd,
                env=dict(env) if env is not None else None,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                start_new_session=os.name != "nt",
            )
        except FileNotFoundError as exc:
            raise ToolError(f"{args[0]} is not installed") from exc
        try:
            code = process.wait(timeout)
        except subprocess.TimeoutExpired as exc:
            _stop_tree(process)
            raise ToolTimeout(
                f"{Path(args[0]).stem} took longer than {timeout:.0f} seconds"
            ) from exc
        except BaseException:
            _stop_tree(process)
            raise
        return Completed(code, _text(out), _text(err))


def run_tool(
    args: Sequence[str], cwd: Path, timeout: float = 120, env: Mapping[str, str] | None = None
) -> str:
    """Return stdout, or raise ToolError when the program fails or runs too long."""
    done = run(args, cwd, timeout, env)
    if done.code != 0:
        lines = done.err.strip().splitlines()
        raise ToolError(lines[-1] if lines else f"{args[0]} exited with {done.code}")
    return done.out


def _text(file) -> str:
    file.seek(0)
    return file.read().decode("utf-8", "replace").replace("\r\n", "\n")


def _stop_tree(process: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False
        )
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.kill()
    process.wait()
