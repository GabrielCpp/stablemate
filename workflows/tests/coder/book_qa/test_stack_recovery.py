"""Operator stack recovery in QaOwner before entering the seat's work turn."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

from workhorse.pyflow import park as pyflow_park
from workhorse.pyflow.engine import RunEnv

from coder.book_qa.test_flow import _Agent, _Book, _flow, _Stack, book, lane, stack

__all__ = ["book", "lane", "stack"]


def test_a_stack_repaired_by_the_operator_is_brought_up_before_the_seat_starts(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """Once the operator repairs SSO or Docker and answers, the lane must bring the stack up before the seat runs."""
    stack.ready = "no"
    book()
    agent = _Agent(lane)

    def repair_and_answer(path: Path, **kwargs: Any) -> None:
        stack.ready = "yes"
        path.write_text("STATUS: ANSWERED\n\nRefreshed AWS SSO.\n", encoding="utf-8")

    with patch.object(pyflow_park, "wait_for_answer", repair_and_answer):
        result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert stack.ensured == 2, stack.ensured
    assert agent.counts() == {"qa-book": 1}, agent.counts()
