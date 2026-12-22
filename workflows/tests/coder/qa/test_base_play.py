"""The books as they stood at story start: played before the seat, handed to it and to the end review, and judged there."""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv
from workhorse.templates import render

from coder.qa.test_flow import API_CHANGED, REVIEWED, _Agent, _Book, _flow, _spec_dir, _Stack, book, lane, stack
from workhorse_workflows.coder.qa.base import _why_refused
from workhorse_workflows.coder.role import role

__all__ = ["book", "lane", "stack"]


BASE_RED = "# api\n\n## FAIL Onboard staff\n\n- the site admin changes a role: 403\n"
CLAIMED = {"red": 1, "verdict": "claimed", "evidence": "criterion 1: the thing exists"}


@dataclass
class _BasedLane:
    """The lane with its base play on: the repo, the scripted book and one drive of the flow."""

    repo: Path
    book: Callable[..., _Book]
    env: Callable[..., RunEnv]
    drive_flow: Callable[..., Any]

    def drive(self, agent: _Agent) -> Any:
        return self.drive_flow(_flow(), self.env(), agent)


@pytest.fixture
def based(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> _BasedLane:
    (_spec_dir() / "qa-base.json").unlink()
    return _BasedLane(lane, book, env, drive_flow)


def test_the_first_visit_plays_the_unedited_book_before_the_seat_and_hands_it_the_red_plays(based: _BasedLane) -> None:
    """A step the story's app fails on the book as it stood is a behaviour users had, so the seat must see it before it edits the step."""
    scripted = based.book(run=(1, 0), reports={1: BASE_RED})
    agent = _Agent(based.repo, reviews=({**REVIEWED, "base_verdicts": [CLAIMED]},))

    result = based.drive(agent)

    assert result.status == "passed", result
    base = _spec_dir() / "qa" / "base" / "api"
    first = scripted.argv["run"][0]
    assert first[first.index("--out") + 1] == str(base), first
    red = {"service": "api", "journey": "Onboard staff", "report": str(base / "report.md")}
    kept = json.loads((_spec_dir() / "qa-base.json").read_text(encoding="utf-8"))
    assert kept["reds"] == [red], kept
    assert agent.args[0]["base_reds"] == [red], agent.args[0]
    assert agent.review_args[0]["base_reds"] == [red], agent.review_args[0]
    assert "## What the books held before the story" in (_spec_dir() / "qa-review.md").read_text(encoding="utf-8")


def test_a_play_the_book_refused_to_start_is_unjudged_and_never_red(based: _BasedLane) -> None:
    """A refused command says nothing of the app, so a red entry would blame the story for a play nobody made."""
    based.book(run=(2, 0))
    agent = _Agent(based.repo)

    result = based.drive(agent)

    assert result.status == "passed", result
    kept = json.loads((_spec_dir() / "qa-base.json").read_text(encoding="utf-8"))
    assert kept["reds"] == [], kept
    assert kept["unjudged"] == ["api: run said exit 2"], kept


def test_a_play_the_book_stopped_halfway_keeps_the_reason_and_not_the_calls_that_passed() -> None:
    output = "services.acme.api:\nok  ListStaff\nok  AddStaff\nerror: nothing in the stack gives staff_id\n"

    assert _why_refused(output) == "error: nothing in the stack gives staff_id"
    assert _why_refused("run said exit 2\n") == "run said exit 2"


def test_a_red_play_the_review_judges_a_regression_goes_back_to_the_developer_unstamped(based: _BasedLane) -> None:
    scripted = based.book(changed={"services.api": API_CHANGED}, run=(1, 0), reports={1: BASE_RED})
    broke = {
        "red": 1,
        "verdict": "regression",
        "evidence": "the site admin can no longer change a role: 403",
        "target": "acme/role.go:12",
        "repair": "let the site admin assign roles again",
    }

    result = based.drive(_Agent(based.repo, reviews=({**REVIEWED, "base_verdicts": [broke]},)))

    assert result.status == "refix", result
    [filed] = result.defects
    assert filed.payload["summary"].startswith("acme/role.go:12: "), filed
    assert "`api` journey `Onboard staff`" in filed.payload["summary"], filed
    assert scripted.argv["verified"] == []
    review = (_spec_dir() / "qa-review.md").read_text(encoding="utf-8")
    assert "regression" in review and "403" in review, review


def test_a_red_play_the_review_left_unjudged_gets_one_more_review_turn(based: _BasedLane) -> None:
    based.book(run=(1, 0), reports={1: BASE_RED})
    agent = _Agent(based.repo, reviews=(REVIEWED, {**REVIEWED, "base_verdicts": [CLAIMED]}))

    result = based.drive(agent)

    assert result.status == "passed", result
    assert len(agent.review_args) == 2
    assert "no verdict for red play 1" in agent.review_args[1]["report"], agent.review_args[1]["report"]


def test_a_kept_base_play_is_read_back_and_not_played_again(based: _BasedLane) -> None:
    red = {"service": "api", "journey": "Onboard staff", "report": "kept.md"}
    (_spec_dir() / "qa-base.json").write_text(json.dumps({"played": True, "reds": [red], "unjudged": []}), encoding="utf-8")
    scripted = based.book()
    agent = _Agent(based.repo, reviews=({**REVIEWED, "base_verdicts": [CLAIMED]},))

    result = based.drive(agent)

    assert result.status == "passed", result
    assert len(scripted.argv["run"]) == 1, scripted.argv["run"]
    assert agent.args[0]["base_reds"] == [red], agent.args[0]


def test_a_green_base_play_hands_the_seat_no_red_play(based: _BasedLane) -> None:
    scripted = based.book()
    agent = _Agent(based.repo)

    result = based.drive(agent)

    assert result.status == "passed", result
    assert len(scripted.argv["run"]) == 2, scripted.argv["run"]
    assert agent.args[0]["base_reds"] == []


def test_the_prompts_render_the_red_plays_of_the_books_as_they_stood(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    coder = Path(role.__file__).resolve().parent.parent
    reds = [{"service": "api", "journey": "Onboard staff", "report": "r.md"}]

    seat = render("qa/prompts/qa-book.md", {"_node_cwd": str(repo), "services": ["api"], "base_reds": reds}, coder)
    review = render("qa/prompts/qa-review.md", {"_node_cwd": str(repo), "services": ["api"], "criteria": ["a"], "base_reds": reds}, coder)

    assert "journey `Onboard staff`" in seat and "Never hand the step to another actor" in seat
    assert "1. `api`, journey `Onboard staff`: `r.md`" in review
    for prompt in (seat, review):
        assert "Nobody checked that these steps passed before" in prompt and "cannot do now" not in prompt
    for verdict in ("claimed", "book", "repaired", "regression"):
        assert f"`{verdict}`" in review, verdict


def test_the_seat_plays_held_values_and_a_failed_load_against_the_base(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    coder = Path(role.__file__).resolve().parent.parent

    seat = render("qa/prompts/qa-book.md", {"_node_cwd": str(repo), "services": ["api"], "story_base": "abc123"}, coder)

    assert "already holds a value the new options leave out" in seat
    assert "a load of the options that fails" in seat
    assert "never from the story's changed code" in seat
