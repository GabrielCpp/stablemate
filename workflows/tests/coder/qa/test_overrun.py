"""A journey that outlives its own limit: it goes to the builder once, reaches the operator the second time, and never counts as passed."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv

from coder.qa.parked import _Parked, _Resolve
from coder.qa.test_flow import _Agent, _Book, _flow, _Stack, book, lane, stack

__all__ = ["book", "lane", "stack"]


def _after_a_repair(lane: Path) -> _Agent:
    agent = _Agent(lane, built="")
    agent.build("fixed.txt")
    return agent


def test_a_journey_stopped_at_its_limit_goes_to_the_developer_with_the_choices(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], resolve: _Resolve
) -> None:
    """An export that takes ten minutes used to block the story on a person, though the builder could look into it."""
    book(stops={1: ("Export a year",)})
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "refix", result
    assert agent.calls == [] and resolve.asked == []
    [report] = result.problems
    assert "- `api: Export a year`" in report and "Other`" not in report, report
    assert "--journey-minutes" in report, report


def test_a_journey_stopped_again_after_a_repair_goes_to_the_operator(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], resolve: _Resolve
) -> None:
    book(stops={1: ("Export a year",)})
    drive_flow(_flow(), env(), _Agent(lane))
    book(stops={1: ("Export a year",)})
    agent = _after_a_repair(lane)

    resolve.park = True
    with pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert agent.calls == [], agent.calls
    (asked,) = resolve.asked
    assert "outlived their own limit again" in asked.note and "- `api: Export a year`" in asked.note, asked


def test_the_answer_of_the_operator_goes_to_the_developer_and_starts_the_count_again(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], resolve: _Resolve
) -> None:
    book(stops={1: ("Export a year",)})
    drive_flow(_flow(), env(), _Agent(lane))
    book(stops={n: ("Export a year",) for n in (1, 2)})

    result = drive_flow(_flow(), env(), _after_a_repair(lane))

    assert result.status == "refix", result
    assert len(resolve.asked) == 1, resolve.asked
    stopped, answered = result.problems
    assert "did not end within their own limit" in stopped, stopped
    assert answered.startswith("Check: the operator's answer") and resolve.answer in answered, answered


def test_another_journey_stopped_after_the_first_goes_to_the_developer(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], resolve: _Resolve
) -> None:
    book(stops={1: ("Export a year",)})
    drive_flow(_flow(), env(), _Agent(lane))
    book(stops={1: ("Import a year",)})

    result = drive_flow(_flow(), env(), _after_a_repair(lane))

    assert result.status == "refix", result
    assert resolve.asked == []
    assert "- `api: Import a year`" in result.problems[0], result.problems
