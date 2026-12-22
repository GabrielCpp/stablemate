"""The review report: its top line and its markdown, rendered from the report value."""
from __future__ import annotations

from workhorse_workflows.coder.review.value import ReviewOutcome


def top_line(report: ReviewOutcome, repos: int) -> str:
    """The one line that says what the reading of `repos` repo(s) found."""
    if report.status == "unread":
        return f"Unread: {report.summary}" if report.summary else "Unread."
    return f"Read {repos} repo(s): {len(report.cases)} missing case(s), {len(report.remarks)} remark(s)."


def render(report: ReviewOutcome) -> str:
    """The report as markdown: the top line, the cases it found missing and the remarks beside them."""
    out = [report.summary, "", "## Missing cases", ""]
    if not report.cases:
        out.append("None.")
    for found in report.cases:
        payload = found.payload
        out += [f"### {payload['summary']}", "", f"- Id: {found.id}", f"- Rule: {payload['rule']}", f"- Source: {payload['source']}", ""]
    out += ["## Remarks", ""] + ([f"- {item.payload['summary']}" for item in report.remarks] or ["None."]) + [""]
    return "\n".join(out)


__all__ = ["render", "top_line"]
