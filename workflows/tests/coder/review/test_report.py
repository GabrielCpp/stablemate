"""The review report's top line and markdown."""
from __future__ import annotations

from workhorse.worklist import WorkItem

from workhorse_workflows.coder.review.report import render, top_line
from workhorse_workflows.coder.review.value import ReviewOutcome
from workhorse_workflows.coder.work_item import CASE

FOUND = WorkItem(
    id="STORY-1/case-ab12", kind=CASE, status="pending",
    payload={"item": "STORY-1", "summary": "api/main.go:3: never ends", "rule": "every loop has a bound", "source": "criterion 1"},
)

REMARK = WorkItem(
    id="STORY-1/case-cd34", kind=CASE, status="pending",
    payload={"item": "STORY-1", "summary": "api/main.go:9: a copy that agrees", "rule": "", "source": ""},
)


def test_the_top_line_counts_what_the_reading_found() -> None:
    made = ReviewOutcome(status="findings", cases=[FOUND], remarks=[REMARK])

    assert top_line(made, 2) == "Read 2 repo(s): 1 missing case(s), 1 remark(s)."


def test_an_unread_top_line_carries_the_cause() -> None:
    assert top_line(ReviewOutcome(status="unread", summary="the reading failed"), 1) == "Unread: the reading failed"


def test_the_markdown_lists_each_case_with_its_rule_and_source() -> None:
    text = render(ReviewOutcome(status="findings", cases=[FOUND], remarks=[REMARK], summary="top"))

    assert text.startswith("top\n"), text
    assert "### api/main.go:3: never ends" in text, text
    assert "- Rule: every loop has a bound\n- Source: criterion 1" in text, text
    assert "## Remarks\n\n- api/main.go:9: a copy that agrees" in text, text
