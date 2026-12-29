"""Write a scan report as Markdown for people and JSON for the next stages."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from architect.features.scan.domain.models import Finding, Kind, ScanReport, Verdict

SCHEMA_VERSION = 1
HEADINGS = {
    Kind.DEAD_CODE: "Dead code",
    Kind.DUPLICATE: "Duplicates",
    Kind.COMPLEXITY: "Complexity",
    Kind.SECURITY: "Security",
}
MEANINGS = {
    Verdict.CANDIDATE: "All proofs agree and no doubt was found. Still a proposal.",
    Verdict.REVIEW: "There is at least one reason to believe the code matters. A person decides.",
    Verdict.REPORT_ONLY: "For information. The Architect does not fix these by itself.",
}


def write_report(report: ScanReport, folder: Path) -> tuple[Path, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    markdown, data = folder / "report.md", folder / "report.json"
    markdown.write_text(to_markdown(report), encoding="utf-8", newline="\n")
    data.write_text(to_json(report), encoding="utf-8", newline="\n")
    return markdown, data


def to_json(report: ScanReport) -> str:
    body = asdict(report)
    body["findings"] = [{"id": f.id, **asdict(f)} for f in report.findings]
    return json.dumps({"schema": SCHEMA_VERSION, **body}, indent=2, ensure_ascii=False) + "\n"


def to_markdown(report: ScanReport) -> str:
    lines = [f"# Scan of {Path(report.root).name}", "", *_facts(report), "", *_summary(report)]
    if report.skipped:
        lines += ["", "## Not checked", "", "These are gaps, not clean results.", ""]
        lines += [f"- `{s.what}`: {s.reason}" for s in report.skipped]
    for kind, heading in HEADINGS.items():
        if found := report.of(kind):
            lines += ["", f"## {heading}"]
            for verdict in Verdict:
                lines += _group(verdict, [f for f in found if f.verdict is verdict])
    return "\n".join(lines) + "\n"


def _facts(report: ScanReport) -> list[str]:
    commit = f"`{report.commit[:12]}`" if report.commit else "none"
    if report.dirty:
        commit += " with uncommitted changes"
    mode = "application" if report.options.get("app") else "library"
    meaning = (
        "public names are assumed to be used only inside this repo"
        if mode == "application"
        else "public names may be used by code outside this repo"
    )
    return [
        f"- Commit: {commit}",
        f"- Source: {report.source_files} files, {report.source_lines} lines",
        f"- Tests: {report.test_files} files, read only to see what they use",
        f"- Mode: {mode}, so {meaning}",
    ]


def _summary(report: ScanReport) -> list[str]:
    rows = ["| Check | Candidate | Needs review | Report only |", "|---|---|---|---|"]
    for kind, heading in HEADINGS.items():
        counts = " | ".join(str(len(report.of(kind, v))) for v in Verdict)
        rows.append(f"| {heading} | {counts} |")
    return rows + [""] + [f"- **{_label(v)}:** {text}" for v, text in MEANINGS.items()]


def _group(verdict: Verdict, findings: list[Finding]) -> list[str]:
    if not findings:
        return []
    lines = ["", f"### {_label(verdict)} ({len(findings)})"]
    for finding in findings:
        places = ", ".join(f"`{loc.path}:{loc.line}-{loc.end_line}`" for loc in finding.locations)
        lines += [
            "",
            f"**`{finding.symbol}`** {finding.title}  ",
            f"{places} (id {finding.id})",
            "",
        ]
        lines += [f"- Proof: {p}" for p in finding.proofs]
        lines += [f"- Doubt: {d}" for d in finding.doubts]
        if finding.detail:
            lines += ["", "```diff", finding.detail, "```"]
    return lines


def _label(verdict: Verdict) -> str:
    return verdict.value.replace("-", " ").capitalize()
