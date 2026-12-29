"""Say in which views something went wrong."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

_SHOWN = 3


def by_view(found: Mapping[str, Sequence[str]], views: int) -> list[str]:
    """`found` holds what happened, with the names of the views where it did."""
    reasons = []
    for what, places in list(found.items())[:_SHOWN]:
        where = "in every view" if len(places) == views else f"at {', '.join(places)}"
        reasons.append(f"{what} {where}")
    return reasons + ([f"and {len(found) - _SHOWN} more"] if len(found) > _SHOWN else [])
