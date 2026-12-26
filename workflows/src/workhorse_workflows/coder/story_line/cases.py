"""The cases found against one work item since its story was written."""
from __future__ import annotations

from workhorse import worklist as wl

from workhorse_workflows.coder.qa.value import BaseRed
from workhorse_workflows.coder.work_item import CASE, Work, case
from workhorse_workflows.coder.work_item import work as listing


def file_cases(board: wl.WorkList, cases: list[wl.WorkItem]) -> None:
    """Put each case on the board once. One found again is already there."""
    held = {it.id for it in board.items(CASE)}
    board.add(it for it in cases if it.id not in held)


def close_cases(board: wl.WorkList, case_ids: list[str]) -> int:
    """Settle passing cases to done so later turns stop carrying them."""
    return board.settle(case_ids, listing.DONE, CASE) if case_ids else 0


def moved_case(work: Work, red: BaseRed) -> wl.WorkItem:
    """The case of a journey that went red when the finished branch moved onto its base."""
    return case(work, f"{red.service} {red.journey}", "red since the branch moved onto its current base", source=red.report)


def cases_of(board: wl.WorkList, item_id: str) -> list[str]:
    """Every open case found against one item, as the coding turn reads it."""
    return [
        _line(it)
        for it in board.items(CASE)
        if it.payload.get("item") == item_id and it.status != listing.DONE
    ]


def _line(found: wl.WorkItem) -> str:
    payload = found.payload
    parts = [f"{found.id}: {payload.get('summary') or ''}"]
    if payload.get("rule"):
        parts.append(f"Rule: {payload['rule']}")
    if payload.get("source"):
        parts.append(f"Source: {payload['source']}")
    line = " ".join(parts)
    if payload.get("test"):
        line += f"\n\nTest that fails:\n\n{payload['test']}\n\nIt printed:\n\n{payload.get('failure') or ''}\n"
    return line


__all__ = ["cases_of", "close_cases", "file_cases", "moved_case"]
