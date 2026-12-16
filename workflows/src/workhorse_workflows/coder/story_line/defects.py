"""The defects open against one work item, and what its first spent limit was told."""
from __future__ import annotations

from workhorse import worklist as wl

from workhorse_workflows.coder.work_item import work as listing
from workhorse_workflows.coder.review.value import ReviewOutcome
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


def spent_question(board: wl.WorkList, item_id: str, question: str) -> tuple[str, bool]:
    """The question a spent limit asks about one story, with its open defects, and whether the limit was already answered once."""
    said = next((it.note for it in board.items(listing.STORY) if it.id == item_id), "") or ""
    parts = [question]
    if defects := open_defects(board, item_id):
        parts.append("Open defects:\n" + "\n".join(f"- {line}" for line in defects))
    if said:
        parts.append(f"This limit was spent before on this story, and the answer was:\n\n{said}")
    return "\n\n".join(parts), bool(said)


def keep_answer(board: wl.WorkList, item_id: str, answer: str) -> None:
    """Keep the answer to a spent limit on its story, so the next one knows it was asked."""
    board.mark(item_id, listing.ACTIVE, listing.STORY, note=answer or "no answer text")


def file_report(board: wl.WorkList, report: ReviewOutcome) -> None:
    """File the defects a review confirmed, prune the ones it closed and requeue the ones it found still open."""
    board.add(report.defects)
    for item_id in report.closed:
        board.prune(item_id, kind=DEFECT)
    if report.still_open:
        board.requeue(report.still_open, "the review found it still open", kind=DEFECT)
