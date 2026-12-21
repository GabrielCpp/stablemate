"""The review report's top line and markdown."""
from __future__ import annotations

from workhorse.worklist import WorkItem

from workhorse_workflows.coder.review.report import render, top_line
from workhorse_workflows.coder.review.value import ReviewOutcome
from workhorse_workflows.coder.work_item import DEFECT

DEFECT_ITEM = WorkItem(
    id="STORY-1/defect-ab12", kind=DEFECT, status="pending",
    payload={"item": "STORY-1", "summary": "api/main.go:3: never ends", "cause": "bound it"},
)


REMARK_ITEM = WorkItem(
    id="STORY-1/defect-cd34", kind=DEFECT, status="pending",
    payload={"item": "STORY-1", "summary": "api/main.go:9: a copy that agrees", "cause": "call the helper"},
)


def test_the_top_line_counts_what_the_reading_found_and_closed() -> None:
    made = ReviewOutcome(status="findings", defects=[DEFECT_ITEM], closed=["a", "b"], still_open=["c"])

    assert top_line(made, 2) == "Read 2 repo(s): 1 defect(s) confirmed, 0 remark(s), 2 closed, 1 still open."


def test_an_unread_top_line_carries_the_cause() -> None:
    assert top_line(ReviewOutcome(status="unread", summary="the reading failed"), 1) == "Unread: the reading failed"


def test_the_markdown_lists_defects_closed_and_open() -> None:
    made = ReviewOutcome(status="findings", defects=[DEFECT_ITEM], closed=["a"], still_open=["c"], remarks=[REMARK_ITEM], summary="top")

    text = render(made)

    assert text.startswith("top\n"), text
    assert "### api/main.go:3: never ends" in text and "- Cause: bound it" in text, text
    assert "## Remarks\n\n- api/main.go:9: a copy that agrees" in text, text
    assert "## Closed\n\n- a" in text and "## Still open\n\n- c" in text, text
