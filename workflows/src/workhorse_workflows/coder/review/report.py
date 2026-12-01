"""The review report: its top line and its markdown, rendered from the report value."""
from __future__ import annotations

from collections.abc import Sequence

from workhorse_workflows.coder.shared.schemas.review import Mark, ReviewReport


def _weaker(line: str, report: ReviewReport) -> str:
    """`line` with the shortfalls of the reading after it."""
    if not report.shortfalls:
        return line
    joined = "; ".join(report.shortfalls)
    if report.status == "unread":
        return f"{line} Unread: {joined}."
    return f"{line} Weaker than ranked: {joined}."


def top_line(report: ReviewReport, base: str) -> str:
    """The one line that says who read the change, what held and what was weaker than ranked."""
    if report.status == "nothing":
        left_out = f" Left out: {'; '.join(report.shortfalls)}." if report.shortfalls else ""
        return f"Nothing to review against {base}.{left_out}"
    line = (
        f"Read by {report.reviewer or 'nobody'} on {report.cli or 'an unnamed CLI'} ({report.power}): "
        f"{len(report.confirmed)} confirmed, {len(report.dropped)} dropped, {len(report.unverified)} unverified."
    )
    return _weaker(line, report)


def closing_line(report: ReviewReport, marks: Sequence[Mark]) -> str:
    """The top line of a story's review once its repair was read: what held of the confirmed findings."""
    count = {outcome: sum(1 for m in marks if m.outcome == outcome) for outcome in ("closed", "decline-accepted", "open")}
    line = (
        f"Read by {report.reviewer or 'nobody'} on {report.cli or 'an unnamed CLI'} ({report.power}): "
        f"{len(report.confirmed)} confirmed, {count['closed']} closed, "
        f"{count['decline-accepted']} declined and accepted, {count['open']} open."
    )
    return _weaker(line, report)


def render(report: ReviewReport) -> str:
    """The report as markdown: the top line, the repos, the findings, the unverified, the time and the dropped."""
    out = [report.summary, ""]
    out.append("## Reviewed")
    out.append("")
    out += [
        f"- `{r.path}`: `{r.base}` to `{r.head}`{' plus uncommitted changes' if r.dirty else ''}"
        for r in report.reviewed
    ] or ["- nothing"]
    out += ["", "## Confirmed findings", ""]
    if not report.confirmed:
        out.append("None.")
    for verdict in report.confirmed:
        out += [
            f"### {verdict.target}",
            "",
            f"- Category: {verdict.category}",
            f"- Issue: {verdict.issue}",
            f"- Repair: {verdict.repair}",
            f"- Evidence: {verdict.evidence}",
            "",
        ]
    if report.unverified:
        out += ["## Unverified candidates", ""]
        out += [f"- `{c.target}` ({c.category}, from {c.source}): {c.issue}" for c in report.unverified]
        out.append("")
    out += ["## Time", "", f"{report.seconds:.0f} seconds in agent turns.", ""]
    if report.dropped:
        out += ["## Dropped candidates", ""]
        out += [f"- Candidate {v.number}: {v.evidence}" for v in report.dropped]
        out.append("")
    return "\n".join(out)


__all__ = ["closing_line", "render", "top_line"]
