"""Scoring a review against known defects: a confirmed finding on the same file near the known line."""
from __future__ import annotations

from typing import Literal

import pytest

from workhorse_workflows.coder.review.kept import Change, Known
from workhorse_workflows.coder.review.scoring import (
    Row,
    names,
    render,
    score,
    summarize,
    summary_line,
    unread_row,
)
from workhorse_workflows.coder.shared.schemas.review import ReviewReport, Verdict

Status = Literal["clean", "findings", "unverified", "unread", "nothing"]

KNOWN = Known(path="pkg/mod.py", line=100, defect="it loops")
CHANGE = Change(
    name="c1",
    repo="/r",
    base="a",
    head="b",
    known=(KNOWN, Known(path="pkg/other.py", line=5, defect="it leaks")),
)


def verdict(target: str) -> Verdict:
    return Verdict(
        number=1, outcome="confirmed", evidence="e", target=target, issue="i", repair="r", category="Bug"
    )


def report(*targets: str, status: Status = "findings", dropped: int = 0, seconds: float = 12.0) -> ReviewReport:
    return ReviewReport(
        status=status,
        confirmed=[verdict(t) for t in targets],
        dropped=[verdict("x:1").model_copy(update={"outcome": "dropped"}) for _ in range(dropped)],
        seconds=seconds,
    )


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("pkg/mod.py:100", True),
        ("pkg/mod.py:115", True),
        ("pkg/mod.py:85", True),
        ("repo/pkg/mod.py:110", True),
        ("pkg/mod.py:116", False),
        ("pkg/mod.py:84", False),
        ("pkg/elsewhere.py:100", False),
        ("xpkg/mod.py:100", False),
        ("no line here", False),
    ],
)
def test_a_target_names_the_known_defect_only_on_its_file_within_fifteen_lines(target: str, expected: bool) -> None:
    assert names(target, KNOWN) is expected


def test_a_confirmed_finding_near_the_known_line_is_caught() -> None:
    row = score(CHANGE, "brief", report("pkg/mod.py:110"))

    assert (row.caught, row.known, row.other_confirmed) == (1, 2, 0)
    assert row.caught_defects == ("it loops",)


def test_a_finding_far_from_the_known_line_is_other_confirmed_not_caught() -> None:
    row = score(CHANGE, "brief", report("pkg/mod.py:300"))

    assert (row.caught, row.other_confirmed) == (0, 1)


def test_a_finding_in_another_file_is_other_confirmed_not_caught() -> None:
    row = score(CHANGE, "brief", report("pkg/new.py:100"))

    assert (row.caught, row.other_confirmed) == (0, 1)


def test_two_findings_on_one_known_defect_count_it_once() -> None:
    row = score(CHANGE, "brief", report("pkg/mod.py:100", "pkg/mod.py:101", "pkg/other.py:5", "z.py:1"))

    assert (row.caught, row.other_confirmed) == (2, 1)


def test_the_row_carries_dropped_seconds_and_status() -> None:
    row = score(CHANGE, "brief", report(dropped=3, status="clean", seconds=7.0))

    assert (row.dropped, row.seconds, row.status, row.caught) == (3, 7.0, "clean", 0)


def test_an_unread_report_is_an_unread_row_that_caught_nothing() -> None:
    row = score(CHANGE, "brief", report("pkg/mod.py:100", status="unread"))

    assert (row.status, row.caught, row.other_confirmed) == ("unread", 0, 0)
    assert unread_row(CHANGE, "brief", "no tree").note == "no tree"


def test_a_summary_adds_a_reviewers_rows_across_the_set() -> None:
    rows = [
        Row(change="a", reviewer="x", known=1, caught=1, other_confirmed=2, seconds=10.0, status="findings"),
        Row(change="b", reviewer="x", known=2, caught=0, other_confirmed=1, seconds=5.0, status="unread"),
        Row(change="a", reviewer="y", known=1, caught=0, seconds=1.0, status="clean"),
    ]

    summaries = summarize(rows)

    assert [s.reviewer for s in summaries] == ["x", "y"]
    assert summary_line(summaries[0]) == "x: caught 1 of 3 known, 3 other confirmed, 15 seconds, 1 unread"
    assert summary_line(summaries[1]) == "y: caught 0 of 1 known, 0 other confirmed, 1 seconds"
    table = render(rows, summaries)
    assert "| a | x | 1 of 1 | 2 | 0 | 10 | findings |" in table
