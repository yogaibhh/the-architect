"""Which findings this version works on, and how much of a fix it can prove."""

from __future__ import annotations

from architect.features.web.domain.models import AuditRun, Place, WebFinding

PROVABLE = {"color-contrast", "landmark-one-main"}
NAMING = {"image-alt", "button-name", "link-name", "label"}
"""A script can see that a name exists. Whether it is the right name is up to a person."""
SUPPORTED = PROVABLE | NAMING


def find_findings(runs: tuple[AuditRun, ...]) -> list[WebFinding]:
    findings = []
    for name in sorted({name for run in runs for name in run.failed}):
        hits = [run for run in runs if name in run.failed]
        places: dict[tuple[str, str], Place] = {}
        for run in hits:
            for place in run.failed[name].places:
                places.setdefault((place.selector, place.snippet), place)
        findings.append(
            WebFinding(
                id=name,
                title=hits[0].failed[name].title,
                modes=tuple(dict.fromkeys(run.mode for run in hits)),
                places=tuple(places.values()),
            )
        )
    return findings


def unstable_audits(runs: tuple[AuditRun, ...]) -> list[str]:
    """Audits that fail in only some runs of the same page in the same mode."""
    found = set()
    for mode in {run.mode for run in runs}:
        same = [set(run.failed) for run in runs if run.mode is mode]
        found |= set.union(*same) - set.intersection(*same)
    return sorted(found)
