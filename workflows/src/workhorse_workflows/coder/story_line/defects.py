"""The defects open against one work item."""
from __future__ import annotations

from collections.abc import Callable

from workhorse import worklist as wl

from workhorse_workflows.coder.shared import causes
from workhorse_workflows.coder.shared import work as listing
from workhorse_workflows.coder.shared.judge import Judge, Question, ReadingJudge, RuleJudge, Tiered
from workhorse_workflows.coder.shared.schemas.judge import Ruling
from workhorse_workflows.coder.shared.schemas.review import ReviewOutcome
from workhorse_workflows.coder.work_item import DEFECT


def open_defects(board: wl.WorkList, item_id: str) -> list[str]:
    """The open defects against one item as `id: summary` lines, marked active."""
    defects = [
        it
        for it in board.items(DEFECT)
        if it.payload.get("item") == item_id and it.status in (listing.PENDING, listing.ACTIVE)
    ]
    for it in defects:
        board.mark(it.id, listing.ACTIVE, DEFECT)
    return [f"{it.id}: {it.payload.get('summary') or ''}" for it in defects]


def file_report(board: wl.WorkList, report: ReviewOutcome) -> None:
    """File the defects a review confirmed, prune the ones it closed and requeue the ones it found still open."""
    board.add(report.defects)
    for item_id in report.closed:
        board.prune(item_id, kind=DEFECT)
    if report.still_open:
        board.requeue(report.still_open, "the review found it still open", kind=DEFECT)


def tiered_judge(read: Callable[[Question], Ruling]) -> Judge:
    """The word rule first, then `read` for what it left."""
    return Tiered(RuleJudge({"cause": causes.cause_rule}), ReadingJudge(read))
