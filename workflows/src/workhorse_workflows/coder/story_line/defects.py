"""The defects open against one work item, and what its look backs were told."""
from __future__ import annotations

import re

from workhorse import worklist as wl

from workhorse_workflows.coder.work_item import work as listing
from workhorse_workflows.coder.review.value import ReviewOutcome
from workhorse_workflows.coder.work_item import DEFECT


LOOK_BACKS = 4
_ANSWER = re.compile(r"^## Look back \d+$", re.MULTILINE)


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


def _answers(board: wl.WorkList, item_id: str) -> str:
    """What the earlier look backs of one story were told, each under its own heading."""
    return next((it.note for it in board.items(listing.STORY) if it.id == item_id), "") or ""


def spent_question(board: wl.WorkList, item_id: str, question: str, growth: str) -> tuple[str, bool]:
    """The question a look back asks about one story, with its growth and its open defects, and whether the agent turns had their share."""
    said = _answers(board, item_id)
    parts = [question]
    if growth:
        parts.append(growth)
    if defects := open_defects(board, item_id):
        parts.append("Open defects:\n" + "\n".join(f"- {line}" for line in defects))
    if said:
        parts.append(f"This story was looked back on before, and the answers were:\n\n{said}")
    return "\n\n".join(parts), len(_ANSWER.findall(said)) >= LOOK_BACKS


def keep_answer(board: wl.WorkList, item_id: str, answer: str) -> None:
    """Keep the answer to a look back on its story after the earlier ones, so the next one reads them all."""
    said = _answers(board, item_id)
    entry = f"## Look back {len(_ANSWER.findall(said)) + 1}\n\n{answer or 'no answer text'}"
    board.mark(item_id, listing.ACTIVE, listing.STORY, note=f"{said}\n\n{entry}" if said else entry)


def file_report(board: wl.WorkList, report: ReviewOutcome) -> None:
    """File the defects a review confirmed, prune the ones it closed and requeue the ones it found still open."""
    board.add(report.defects)
    for item_id in report.closed:
        board.prune(item_id, kind=DEFECT)
    if report.still_open:
        board.requeue(report.still_open, "the review found it still open", kind=DEFECT)
