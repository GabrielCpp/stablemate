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


def test_play_re_ensures_stack_when_hold_copy_reports_copy_is_gone(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """When a resumed run finds its leased copy dead or gone at play, QA brings it back up before running books."""
    book()
    agent = _Agent(lane)
    setattr(stack, "hold_ok", False)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert stack.ensured >= 2, stack.ensured


def test_play_parks_on_operator_when_re_ensuring_a_dead_copy_fails(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: _Resolve,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If a lost stack copy cannot be brought back up at play, QA parks on the operator gate instead of playing against nothing."""
    book()
    agent = _Agent(lane)
    setattr(stack, "hold_ok", False)

    calls = 0
    original_ensure = stack.install

    def fail_second_ensure(self: Any) -> Any:
        stack.ready = "yes"
        setattr(stack, "hold_ok", True)
        return orig_resolve(self)

    orig_resolve = resolve.flow.start
    monkeypatch.setattr(resolve.flow, "start", fail_second_ensure)

    from workhorse_workflows.coder.qa import qa as qa_flow
    from workhorse.pyflow.blueprint import NODE_ATTR, node_spec
    from dataclasses import replace

    orig_node = getattr(qa_flow, "ensure_stack")
    orig_fn = node_spec(orig_node).fn

    def scripted_ensure(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 2:
            stack.ready = "no"
        return orig_fn(*args, **kwargs)

    setattr(scripted_ensure, NODE_ATTR, replace(node_spec(orig_node), fn=scripted_ensure))
    monkeypatch.setattr(qa_flow, "ensure_stack", scripted_ensure)
    assert original_ensure is not None

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert calls == 2, calls
    assert len(resolve.asked) == 1
    assert "The stack did not come up" in resolve.asked[0].note
