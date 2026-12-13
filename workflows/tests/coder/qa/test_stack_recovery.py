"""Operator stack recovery in the book lane before entering the seat's work turn."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv

from coder.qa.parked import _Resolve
from coder.qa.test_flow import _Agent, _Book, _flow, _Stack, book, lane, stack

__all__ = ["book", "lane", "stack"]


def test_a_stack_repaired_by_the_operator_is_brought_up_before_the_seat_starts(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: _Resolve,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Once the operator repairs SSO or Docker and answers, the lane must bring the stack up before the seat runs."""
    stack.ready = "no"
    book()
    agent = _Agent(lane)

    original = resolve.flow.start

    def repair_and_answer(self: Any) -> Any:
        stack.ready = "yes"
        return original(self)

    monkeypatch.setattr(resolve.flow, "start", repair_and_answer)
    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert stack.ensured == 2, stack.ensured
    assert agent.counts() == {"qa-book": 1}, agent.counts()
