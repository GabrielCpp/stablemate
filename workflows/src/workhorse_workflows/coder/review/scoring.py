"""Score a review against the defects a change is known to carry, with no judgement by a model."""
from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence

from workhorse_workflows.coder.review.kept import Change, Known
from workhorse_workflows.coder.shared.schemas.review import ReviewReport
from workhorse_workflows.kit.result import Result

LINE_WINDOW = 15

_TARGET = re.compile(r"^(?P<path>.+?):(?P<line>\d+)")


class Row(Result):
    """One reviewer's reading of one change."""

    change: str
    reviewer: str
    known: int
    caught: int
    caught_defects: tuple[str, ...] = ()
    other_confirmed: int = 0
    dropped: int = 0
    seconds: float = 0.0
    status: str
    note: str = ""


class Summary(Result):
    """One reviewer's rows added up across the set."""

    reviewer: str
    known: int
    caught: int
    other_confirmed: int
    seconds: float
    unread: int


def names(target: str, known: Known) -> bool:
    """Whether a finding's `target` is the known defect: the same file, a line within the window."""
    found = _TARGET.match(target.strip())
    if found is None:
        return False
    path = found["path"].removeprefix("./")
    if path != known.path and not path.endswith(f"/{known.path}"):
        return False
    return abs(int(found["line"]) - known.line) <= LINE_WINDOW


def score(change: Change, reviewer: str, report: ReviewReport) -> Row:
    """The row of `reviewer` on `change`. A reading that ended unread caught nothing and confirmed nothing."""
    unread = report.status == "unread"
    targets = [] if unread else [v.target for v in report.confirmed]
    caught = tuple(k.defect for k in change.known if any(names(t, k) for t in targets))
    other = sum(1 for t in targets if not any(names(t, k) for k in change.known))
    return Row(
        change=change.name,
        reviewer=reviewer,
        known=len(change.known),
        caught=len(caught),
        caught_defects=caught,
        other_confirmed=other,
        dropped=len(report.dropped),
        seconds=report.seconds,
        status=report.status,
        note="; ".join(report.shortfalls),
    )


def unread_row(change: Change, reviewer: str, note: str) -> Row:
    """The row of a reading that could not start."""
    return Row(change=change.name, reviewer=reviewer, known=len(change.known), caught=0, status="unread", note=note)


def summarize(rows: Sequence[Row]) -> tuple[Summary, ...]:
    """One summary per reviewer, in the order the reviewers first appear."""
    grouped: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        grouped[row.reviewer].append(row)
    return tuple(
        Summary(
            reviewer=name,
            known=sum(r.known for r in group),
            caught=sum(r.caught for r in group),
            other_confirmed=sum(r.other_confirmed for r in group),
            seconds=sum(r.seconds for r in group),
            unread=sum(1 for r in group if r.status == "unread"),
        )
        for name, group in grouped.items()
    )


def summary_line(summary: Summary) -> str:
    """The one line that says how a reviewer did across the set."""
    unread = f", {summary.unread} unread" if summary.unread else ""
    return (
        f"{summary.reviewer}: caught {summary.caught} of {summary.known} known, "
        f"{summary.other_confirmed} other confirmed, {summary.seconds:.0f} seconds{unread}"
    )


def render(rows: Sequence[Row], summaries: Sequence[Summary]) -> str:
    """The comparison as markdown: a summary line per reviewer, then one table row per reading."""
    out = ["# Review comparison", "", "## Reviewers", ""]
    out += [f"- {summary_line(s)}" for s in summaries]
    out += ["", "## Readings", ""]
    out += ["| change | reviewer | caught | other confirmed | dropped | seconds | status |", "|---|---|---|---|---|---|---|"]
    out += [
        f"| {r.change} | {r.reviewer} | {r.caught} of {r.known} | {r.other_confirmed} | {r.dropped} "
        f"| {r.seconds:.0f} | {r.status} |"
        for r in rows
    ]
    caught = [r for r in rows if r.caught_defects]
    if caught:
        out += ["", "## Caught", ""]
        out += [f"- {r.change}, {r.reviewer}: {'; '.join(r.caught_defects)}" for r in caught]
    noted = [r for r in rows if r.note]
    if noted:
        out += ["", "## Notes", ""]
        out += [f"- {r.change}, {r.reviewer}: {r.note}" for r in noted]
    out.append("")
    return "\n".join(out)


__all__ = ["LINE_WINDOW", "Row", "Summary", "names", "render", "score", "summarize", "summary_line", "unread_row"]
