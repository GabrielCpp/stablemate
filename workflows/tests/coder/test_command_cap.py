"""A turn that writes holds no command past two minutes, because the run does the long checks once after it."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv
from workhorse.templates import render

from coder.qa.test_dependents import PLANS
from coder.qa.test_flow import _Agent, _Book, _flow, _Stack, book, lane, stack
from workhorse_workflows import coder
from workhorse_workflows.coder.role.turn_limit import SHORT_COMMAND_CAP_S, owner_profile

__all__ = ["book", "lane", "stack"]

CAPPED_PROMPTS = (
    "dev/prompts/dev-plan.md",
    "dev/prompts/dev-build.md",
    "dev/prompts/dev-follow-up.md",
    "spec/prompts/specify-story.md",
    "review/prompts/review-read.md",
    "review/prompts/review-verify.md",
    "qa/prompts/qa-book.md",
)


def _rendered(prompt: str, tmp_path: Path, **args: object) -> str:
    (tmp_path / ".git").mkdir(exist_ok=True)
    base = {
        "_node_cwd": str(tmp_path),
        "services": ["api"],
        "book_services": ["api"],
        "service_books": "services",
        "service_package": "services",
        "spec_book_paths": ["services/api/publish.py"],
    }
    return " ".join(render(prompt, base | args, Path(coder.__file__).parent).split())


@pytest.mark.parametrize("lane_name", ["dev", "review", "spec", "qa"])
def test_a_lane_that_writes_or_reads_code_stops_a_command_at_two_minutes(lane_name: str) -> None:
    assert owner_profile(lane_name).command_timeout_s == 120


@pytest.mark.parametrize("lane_name", ["ci", "author"])
def test_a_lane_whose_work_is_one_long_command_keeps_its_time(lane_name: str) -> None:
    assert owner_profile(lane_name).command_timeout_s == 1500


@pytest.mark.parametrize("prompt", CAPPED_PROMPTS)
def test_a_capped_prompt_says_when_a_command_is_stopped(prompt: str, tmp_path: Path) -> None:
    text = _rendered(prompt, tmp_path)

    assert f"The run stops any command of this turn after {SHORT_COMMAND_CAP_S // 60} minutes" in text


def test_the_build_prompt_leaves_the_whole_suites_and_the_plays_to_the_run(tmp_path: Path) -> None:
    text = _rendered("dev/prompts/dev-build.md", tmp_path)

    assert "The run then runs every check each touched service declares, all of them" in text
    assert "smoke" not in text
    assert "ostler book run" not in text


def test_the_book_prompt_leaves_the_plays_to_the_run(tmp_path: Path) -> None:
    text = _rendered("qa/prompts/qa-book.md", tmp_path)

    assert "`ostler book run" not in text
    assert "Play nothing yourself" in text


def test_the_book_turn_that_must_play_a_long_journey_alone_gets_the_time_for_it(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    book(plans=PLANS, stops={1: ("Export a year",)})
    agent = _Agent(lane)

    drive_flow(_flow(), env(), agent)

    assert [node.agent.command_timeout_s for node in agent.nodes] == [120, 1500]
    assert "In this turn a command may run 25 minutes" in agent.args[1]["report"]
    assert [node.agent.command_timeout_s for node in agent.review_nodes] == [1500]
