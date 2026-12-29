"""Remember every judgement, above all the rejected ones, so the same idea is not tried twice."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from architect.core.verdict import Judgement


class Finding(Protocol):
    """The part of a finding that identifies it."""

    @property
    def id(self) -> str: ...
    @property
    def kind(self) -> str: ...
    @property
    def symbol(self) -> str: ...


def default_log() -> Path:
    return Path.home() / ".architect" / "runs.jsonl"


def record(
    log: Path, repo: Path, commit: str, finding: Finding, patch: Path, judgement: Judgement
) -> None:
    row = {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "repo": str(repo),
        "commit": commit,
        "finding": {"id": finding.id, "kind": finding.kind, "symbol": finding.symbol},
        "patch": hashlib.sha256(patch.read_bytes()).hexdigest()[:16],
        "status": judgement.status,
        "decided_by": judgement.decided_by,
        "reasons": judgement.reasons,
        "checks": {c.code: c.outcome for c in judgement.checks},
    }
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(row, ensure_ascii=False) + "\n")
