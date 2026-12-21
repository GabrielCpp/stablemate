"""The review report: its top line and its markdown, rendered from the report value."""
from __future__ import annotations

from workhorse_workflows.coder.review.value import ReviewOutcome


def top_line(report: ReviewOutcome, repos: int) -> str:
    """The one line that says what a reading of `repos` repo(s) found and which answered defects it closed."""
    if report.status == "unread":
        return f"Unread: {report.summary}" if report.summary else "Unread."
    return (
        f"Read {repos} repo(s): {len(report.defects)} defect(s) confirmed, "
        f"{len(report.remarks)} remark(s), "
        f"{len(report.closed)} closed, {len(report.still_open)} still open."
    )


def render(report: ReviewOutcome) -> str:
    """The report as markdown: the top line, the defects it confirmed, the remarks beside them and the ids it closed or left open."""
    out = [report.summary, "", "## Defects", ""]
    if not report.defects:
        out.append("None.")
    for defect in report.defects:
        out += [f"### {defect.payload.get('summary', defect.id)}", "", f"- Id: {defect.id}", f"- Cause: {defect.payload.get('cause', '')}", ""]
    out += ["## Remarks", ""] + ([f"- {item.payload.get('summary', item.id)}" for item in report.remarks] or ["None."]) + [""]
    out += ["## Closed", ""] + ([f"- {fid}" for fid in report.closed] or ["None."])
    out += ["", "## Still open", ""] + ([f"- {fid}" for fid in report.still_open] or ["None."])
    out.append("")
    return "\n".join(out)


__all__ = ["render", "top_line"]
