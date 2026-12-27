"""The review of a story: one fresh checker, a failing test for each defect, and where each verdict goes."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from _epics import epics_root
from _milestones import write_design_page
from _workspace import Workspace
from workhorse.pyflow.engine import RunEnv
from workhorse.templates import render

from coder.qa.parked import _Parked, _Resolve
from coder.qa.test_flow import (
    API_CHANGED,
    EPIC,
    JUDGED,
    STORY,
    STORY_MD,
    TEST_FILE,
    TEST_TEXT,
    WORKSPACE_BOOK,
    _Agent,
    _Book,
    _commits,
    _defect,
    _flow,
    _review,
    _spec_dir,
    _Stack,
    _unmet,
    book,
    lane,
    stack,
    workspace_lane,
)
from workhorse_workflows.coder.role import role

__all__ = ["book", "lane", "stack", "workspace_lane"]


def test_an_unmet_verdict_that_no_test_shows_asks_a_person(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: _Resolve,
) -> None:
    """An empty list of defects would pass the story over a criterion the checker said fails."""
    scripted = book(changed={"services.api": API_CHANGED})
    unmet = {"criterion": 1, "verdict": "unmet", "evidence": "no such option"}
    resolve.park = True

    with pytest.raises(_Parked):
        drive_flow(_review(), env(), _Agent(lane, JUDGED | {"verdicts": [unmet, JUDGED["verdicts"][1]]}))

    (asked,) = resolve.asked
    assert "no failing test of its own shows it" in asked.note and "no such option" in asked.note, asked
    assert resolve.modes == ["operator"], resolve.modes
    assert scripted.argv["verified"] == []


def test_a_check_cut_at_its_deadline_asks_resolve_and_resumes_on_the_same_session(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: _Resolve,
) -> None:
    book()
    agent = _Agent(lane, cut=True)

    result = drive_flow(_review(), env(), agent)

    assert result.status == "passed", result
    assert agent.counts() == {"review": 2}, agent.counts()
    (asked,) = resolve.asked
    assert "ran out of its 3 h" in asked.note, asked
    assert "Its session is kept" in asked.note, asked
    first, second = agent.kwargs
    assert first["session_chain"] == second["session_chain"] != ""
    assert second["resume_session"] is True
    assert resolve.answer in str(agent.args[1]["operator_context"]), agent.args[1]
    assert agent.nodes[0].deadline == 10800.0
    assert agent.nodes[1].deadline == agent.nodes[1].timeout == 10800.0


def test_turn_minutes_sets_the_owner_deadline(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    agent = _Agent(lane)

    drive_flow(_review(turn_minutes=7), env(), agent)

    assert agent.nodes[0].deadline == agent.nodes[0].timeout == 420.0


def test_a_product_edit_by_the_checker_is_refused_and_sent_back_uncommitted(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: _Resolve,
) -> None:
    """The checker changes only tests, so a changed product path must not ride into a commit."""
    book()
    agent = _Agent(lane, leaves={"README.md": "stray\n"})
    resolve.park = True

    with pytest.raises(_Parked):
        drive_flow(_review(), env(), agent)

    assert "README.md` is not a test" in agent.args[1]["report"], agent.args[1]["report"]
    assert _commits(lane, git)[0].startswith("feat: build added.py"), _commits(lane, git)


def test_in_a_workspace_a_code_edit_by_the_checker_is_refused(
    workspace_lane: Workspace,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: _Resolve,
) -> None:
    book()
    agent = _Agent(workspace_lane.artifacts, folder=WORKSPACE_BOOK, leaves={str(workspace_lane.api / "app.py"): "x = 1\n"})

    resolve.park = True
    with pytest.raises(_Parked):
        drive_flow(_review(), env(), agent)

    assert "app.py` is not a test" in agent.args[1]["report"], agent.args[1]["report"]
    assert _commits(workspace_lane.artifacts, git)[0].startswith("feat: build added.py")


def test_each_proven_defect_finishes_refix_as_its_own_case_with_no_stamp(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The builder changes the app after a defect, so the commit judged now is not the one to record."""
    scripted = book(changed={"services.api": API_CHANGED})
    agent = _unmet(lane, _defect(lane), _defect(lane, "rule", 0, "acme/api.py:3"))

    result = drive_flow(_review(), env(), agent)

    assert (result.status, result.checked) == ("refix", True), result
    first, second = result.cases
    assert first.payload["summary"].startswith("acme/cli.py:10: "), first
    assert second.payload["summary"].startswith("acme/api.py:3: "), second
    comments = (_spec_dir() / "review.md").read_text(encoding="utf-8")
    assert "the criterion 1 fails" in comments and "the rule 0 fails" in comments
    assert scripted.argv["verified"] == []


def test_an_unobserved_criterion_passes_and_is_written_to_the_review(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    seen = {"criterion": 2, "verdict": "unobserved", "evidence": "nothing shows it"}
    agent = _Agent(lane, JUDGED | {"verdicts": [JUDGED["verdicts"][0], seen]})

    result = drive_flow(_review(), env(), agent)

    assert result.status == "passed", result
    assert "unobserved" in (_spec_dir() / "qa-review.md").read_text(encoding="utf-8")


def test_a_checker_that_leaves_a_criterion_out_runs_once_more_then_asks_resolve(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: _Resolve,
) -> None:
    book()
    agent = _Agent(lane, JUDGED | {"verdicts": [JUDGED["verdicts"][0]]})
    resolve.park = True

    with pytest.raises(_Parked):
        drive_flow(_review(), env(), agent)

    assert len(agent.args) == 2
    assert "no verdict for criterion 2" in agent.args[1]["report"]
    (asked,) = resolve.asked
    assert "check was entered 2 times" in asked.note, asked


def test_a_refix_commits_the_checkers_tests_before_it_returns(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()

    result = drive_flow(_review(), env(), _unmet(lane))

    assert result.status == "refix", result
    landed = _commits(lane, git)[0]
    assert landed.startswith("test(") and "Story: STORY-1" in landed, landed
    assert git(lane, "status", "--porcelain").stdout == ""
    assert stack.released == 1, stack.released


def test_a_repair_that_changes_the_checkers_test_goes_to_the_resolver_whose_answer_lets_it_stand(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: _Resolve,
) -> None:
    book()
    agent = _unmet(lane)
    assert drive_flow(_review(), env(), agent).status == "refix"
    (lane / TEST_FILE).write_text(TEST_TEXT.replace("assert False", "assert True"), encoding="utf-8")
    journey = lane / "services/api/journeys/lists.py"
    journey.parent.mkdir(parents=True, exist_ok=True)
    journey.write_text("class ShareAList(Journey):\n    def steps(self):\n        yield Open.by(reader)\n", encoding="utf-8")
    git(lane, "add", str(journey))
    git(lane, "commit", "-qam", "test: loosen the checker's test")
    (lane / "fixed.txt").write_text("", encoding="utf-8")

    result = drive_flow(_flow(), env(), agent)

    assert [f"-- {TEST_FILE}" in asked.note and "Restore" in asked.note for asked in resolve.asked] == [True], resolve.asked
    assert resolve.modes == ["auto"], resolve.modes
    assert result.status == "passed", result
    assert agent.calls == ["review"], agent.calls


def test_a_checker_that_answers_on_its_second_turn_passes(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    agent = _Agent(lane, JUDGED | {"verdicts": []}, JUDGED)

    result = drive_flow(_review(), env(), agent)

    assert result.status == "passed", result
    assert len(agent.args) == 2


def test_the_criteria_the_plan_and_the_play_reports_reach_the_check(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book()
    place = f"{write_design_page(lane)}#signinemail"
    story = next(epics_root().rglob("story.md"))
    story.write_text(story.read_text(encoding="utf-8").replace("type: story\n", f"type: story\ndelivers: ['{place}']\n", 1), encoding="utf-8")
    agent = _Agent(lane)

    drive_flow(_review(), env(), agent)

    [args] = agent.args
    assert args["criteria"] == ["the thing exists", "the thing is fast"]
    assert args["qa_plan"] == str(_spec_dir() / "qa-plan.md")
    assert args["play_reports"] == str(_spec_dir() / "qa" / "book")
    assert args["delivers"] == [place]


def test_a_story_with_no_criterion_is_still_checked_for_its_change(
    lane: Path,
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    emptied = STORY_MD.replace("- the thing exists", "(none)").replace("- the thing is fast", "(none)")
    write(epics_root() / EPIC / "stories" / STORY / "story.md", emptied)
    book()
    agent = _Agent(lane, {"status": "judged"})

    result = drive_flow(_review(), env(), agent)

    assert result.status == "passed", result
    assert [args["criteria"] for args in agent.args] == [[]], agent.args


def test_the_check_prompt_renders_the_numbered_criteria_and_the_six_verdicts(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    coder = Path(role.__file__).resolve().parent.parent

    text = render("review/prompts/review.md", {"_node_cwd": str(repo), "services": ["api"], "criteria": ["a", "b"]}, coder)

    assert "1. a" in text and "2. b" in text
    for verdict in ("played", "tested", "recorded", "checked", "unobserved", "unmet"):
        assert f"`{verdict}`" in text, verdict
    assert "Never play a whole book" in text
    assert "A local copy of production data that runs on this machine is local" in text


@pytest.mark.parametrize("prompt", ["review/prompts/review.md", "dev/prompts/dev-build.md"])
def test_a_prompt_names_what_the_story_delivers_and_what_waits_for_another(tmp_path: Path, prompt: str) -> None:
    (tmp_path / ".git").mkdir()
    coder = Path(role.__file__).resolve().parent.parent
    said = {"delivers": ["services/desk/note#feature"], "planned_elsewhere": ["services/desk/note#keep: story S2 (Keep a note)"]}

    text = render(prompt, {"_node_cwd": str(tmp_path), "services": ["api"], "criteria": ["a"], **said}, coder)

    assert "only there:\n\n- `services/desk/note#feature`\n" in text, text
    assert "Other open stories deliver these places of the same pages:\n\n- services/desk/note#keep: story S2 (Keep a note)\n" in text, text


def test_a_review_judges_in_one_turn_and_writes_its_verdicts(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    scripted = book(changed={"services.api": API_CHANGED})
    agent = _Agent(lane)

    result = drive_flow(_review(), env(), agent)

    assert (result.status, result.checked) == ("passed", True), result
    assert agent.calls == ["review"], agent.calls
    assert scripted.argv["run"] == [], "a review plays no book itself"
    assert "| 1. the thing exists | played |" in (_spec_dir() / "qa-review.md").read_text(encoding="utf-8")
