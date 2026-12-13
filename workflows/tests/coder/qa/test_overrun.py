"""A journey that outlives its own limit: it wakes the seat once, reaches the operator the second time, and never counts as passed."""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv

from coder.qa.parked import _Parked, _Resolve
from coder.qa.test_base_play import _BasedLane, based
from coder.qa.test_dependents import PLANS
from coder.qa.test_flow import _Agent, _Book, _flow, _spec_dir, _Stack, book, lane, stack

__all__ = ["based", "book", "lane", "stack"]


def test_a_journey_stopped_at_its_limit_wakes_the_seat_with_its_choices(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], resolve: _Resolve
) -> None:
    """An export that takes ten minutes used to block the story on a person, though the agent could look into it."""
    book(stops={1: ("Export a year",)})
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.counts()["qa-book"] == 2, agent.counts()
    assert resolve.asked == []
    report = agent.args[1]["report"]
    assert "- `api: Export a year`" in report and "Other`" not in report, report
    assert "--journey-minutes" in report, report


def test_a_journey_stopped_again_after_the_seat_looked_goes_to_the_operator(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], resolve: _Resolve
) -> None:
    book(stops={1: ("Export a year",), 2: ("Export a year",)})
    agent = _Agent(lane)

    resolve.park = True
    with pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert agent.counts() == {"qa-book": 2}, agent.counts()
    (asked,) = resolve.asked
    assert "outlived their own limit again" in asked.note and "- `api: Export a year`" in asked.note, asked


def test_the_answer_of_the_operator_goes_to_the_seat_and_starts_the_count_again(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], resolve: _Resolve
) -> None:
    book(stops={n: ("Export a year",) for n in (1, 2, 3)})
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    again = [asked for asked in resolve.asked if "outlived their own limit again" in asked.note]
    assert again == resolve.asked[:1], resolve.asked
    assert agent.counts()["qa-book"] == 4, agent.counts()
    assert resolve.answer in str(agent.args[2]["operator_context"]), agent.args[2]


def test_another_journey_stopped_after_the_first_goes_to_the_seat(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], resolve: _Resolve
) -> None:
    book(stops={1: ("Export a year",), 2: ("Import a year",)})
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert resolve.asked == []
    assert agent.counts()["qa-book"] == 3, agent.counts()


def test_a_journey_of_a_dependent_book_is_counted_the_same_way(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], resolve: _Resolve
) -> None:
    book(plans=PLANS, stops={2: ("Add a todo",), 4: ("Add a todo",)})
    agent = _Agent(lane)

    resolve.park = True
    with pytest.raises(_Parked):
        drive_flow(_flow(), env(), agent)

    assert agent.counts() == {"qa-book": 2}, agent.counts()
    assert "- `services.web: Add a todo`" in agent.args[1]["report"], agent.args[1]
    (asked,) = resolve.asked
    assert "- `services.web: Add a todo`" in asked.note, asked


def test_a_base_play_stopped_at_a_journey_s_limit_is_unjudged_and_not_red(based: _BasedLane) -> None:
    """A slow machine is not a behaviour the users lost, so the review is not asked to judge it as one."""
    based.book(plans=PLANS, stops={1: ("Export a year",), 2: ("Add a todo",)})
    agent = _Agent(based.repo)

    result = based.drive(agent)

    assert result.status == "passed", result
    kept = json.loads((_spec_dir() / "qa-base.json").read_text(encoding="utf-8"))
    assert kept["reds"] == [], kept
    assert kept["unjudged"] == ["api: Export a year outlived its own limit", "services.web: Add a todo outlived its own limit"], kept
