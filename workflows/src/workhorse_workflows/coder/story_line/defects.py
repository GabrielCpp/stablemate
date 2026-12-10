"""The defects open against one work item, and the QA findings a passed dev settles."""
from __future__ import annotations

import logging
from collections.abc import Callable

from workhorse import worklist as wl

from workhorse_workflows.coder.shared import causes
from workhorse_workflows.coder.shared import work as listing
from workhorse_workflows.coder.shared.judge import Judge, Question, ReadingJudge, RuleJudge, Tiered
from workhorse_workflows.coder.shared.schemas.judge import Ruling
from workhorse_workflows.coder.shared.schemas.qa import QaFlowResult
from workhorse_workflows.coder.shared.schemas.review import ReviewOutcome
from workhorse_workflows.coder.work_item import DEFECT


def open_defects(board: wl.WorkList, item_id: str) -> list[str]:
    """The open defects against one item as `id: summary` lines, marked active, with the open QA findings filed against it."""
    defects = [
        it
        for it in board.items(DEFECT)
        if it.payload.get("item") == item_id and it.status in (listing.PENDING, listing.ACTIVE)
    ]
    for it in defects:
        board.mark(it.id, listing.ACTIVE, DEFECT)
    lines = [f"{it.id}: {it.payload.get('summary') or ''}" for it in defects]
    for finding in listing.findings_of(board, item_id):
        if finding.payload.get("source") == "qa" and finding.status not in listing.SCHEME.done:
            lines.append(f"{finding.id}: {finding.payload.get('target') or ''} {finding.payload.get('issue') or ''}".strip())
    return lines


def settle_findings(board: wl.WorkList, item_id: str) -> None:
    """Settle the QA findings a passed dev answered."""
    ids = [
        f.id
        for f in listing.findings_of(board, item_id)
        if f.payload.get("source") == "qa" and f.status not in listing.SCHEME.done
    ]
    listing.move(board, ids, listing.SETTLED, kind=listing.FINDING, by="settlement")


def file_report(board: wl.WorkList, report: ReviewOutcome) -> None:
    """File the defects a review confirmed, prune the ones it closed and requeue the ones it found still open."""
    board.add(report.defects)
    for item_id in report.closed:
        board.prune(item_id, kind=DEFECT)
    if report.still_open:
        board.requeue(report.still_open, "the review found it still open", kind=DEFECT)


def file_qa_findings(judge: Judge, board: wl.WorkList, item_id: str, result: QaFlowResult, logger: logging.Logger) -> None:
    """File the product defects a QA proof found against one item, as the next round's findings."""
    number = listing.next_round(board, item_id, "qa")
    filed = causes.file_findings(
        judge, board, item_id, "qa", number, [f.model_dump() for f in result.findings], by="qa"
    )
    logger.info("filed %d QA finding(s) against %s", len(filed), item_id)


def tiered_judge(read: Callable[[Question], Ruling]) -> Judge:
    """The word rule first, then `read` for what it left."""
    return Tiered(RuleJudge({"cause": causes.cause_rule}), ReadingJudge(read))
