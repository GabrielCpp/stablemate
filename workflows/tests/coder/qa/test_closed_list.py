"""The pass after a repair: it replays the books and the checker's tests, and checks no story twice."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from subprocess import CompletedProcess
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv
from workhorse_workflows.coder.qa.check import stored_check

from coder.qa.parked import _Resolve
from coder.qa.test_flow import TEST_FILE, TEST_TEXT, _add_web_book, _Agent, _Book, _flow, _review, _spec_dir, _Stack, _unmet, book, lane, stack

__all__ = ["book", "lane", "stack"]


@dataclass
class _Lane:
    """The repo, the scripted book and one drive of the flow."""

    repo: Path
    book: Callable[..., _Book]
    env: Callable[..., RunEnv]
    drive_flow: Callable[..., Any]

    def drive(self, agent: _Agent) -> Any:
        return self.drive_flow(_flow(), self.env(), agent)

    def judge(self, agent: _Agent) -> Any:
        """Play the story, then have it reviewed."""
        assert self.drive(agent).status == "passed"
        return self.drive_flow(_review(), self.env(), agent)


@pytest.fixture
def repaired(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> _Lane:
    """The lane after a first pass sent its story back and the builder repaired it."""
    based = _Lane(lane, book, env, drive_flow)
    based.book()
    agent = _unmet(based.repo)
    result = based.judge(agent)
    assert result.status == "refix", result
    agent.build("fixed.txt")
    return based


def test_the_pass_after_a_repair_replays_the_books_with_no_agent_turn(repaired: _Lane) -> None:
    """A check on every pass can find one more thing each time, and a story then never ends."""
    scripted = repaired.book()
    agent = _Agent(repaired.repo, built="")

    result = repaired.drive(agent)

    assert result.status == "passed", result
    assert agent.calls == [], agent.calls
    assert len(scripted.argv["run"]) == 1, scripted.argv["run"]


def test_every_book_is_checked_before_any_is_played(
    repaired: _Lane, git: Callable[..., CompletedProcess[str]], write: Callable[[Path, str], Path]
) -> None:
    """A red second book found after the first book's plays throws those plays away."""
    _add_web_book(repaired.repo, git, write)
    scripted = repaired.book(changed={"services.web": "## Stale elements\n- Home: web/page.tsx (1 commits: abc1234)\n"}, check=(0, 1))

    result = repaired.drive(_Agent(repaired.repo, built=""))

    assert result.status == "refix", result
    assert "ostler book check services.web" in result.problems[0], result.problems
    assert scripted.argv["run"] == [], scripted.argv["run"]


def test_a_play_still_red_after_the_repair_goes_back_to_the_developer(repaired: _Lane) -> None:
    repaired.book(run=(1,), reports={1: "# api\n\n## FAIL Share a list\n\n- 500\n"})
    agent = _Agent(repaired.repo, built="")

    result = repaired.drive(agent)

    assert result.status == "refix", result
    assert agent.calls == [], agent.calls
    assert "ostler book run services.api" in result.problems[0], result.problems


def test_changed_criteria_have_the_story_reviewed_again(repaired: _Lane) -> None:
    """The kept check judged other promises, so nobody has judged the new ones."""
    story = next(_spec_dir().parent.glob("story.md"))
    story.write_text(story.read_text(encoding="utf-8").replace("- the thing is fast", "- the thing is small"), encoding="utf-8")
    repaired.book()
    agent = _Agent(repaired.repo, built="")

    result = repaired.drive(agent)

    assert result.status == "passed", result
    assert not result.checked, result
    assert agent.calls == [], agent.calls


def test_an_accepted_checker_test_edit_is_not_asked_again_on_the_next_qa_pass(
    repaired: _Lane, resolve: _Resolve
) -> None:
    repaired.book(run=(1,))
    agent = _Agent(repaired.repo, built="")
    agent.build(TEST_FILE, TEST_TEXT.replace("False", "True"))

    first = repaired.drive(agent)
    assert first.status == "refix", first
    assert len(resolve.asked) == 1, resolve.asked
    assert len(first.closed_cases) == 1, first.closed_cases

    repaired.book()
    second = repaired.drive(_Agent(repaired.repo, built=""))

    assert second.status == "passed", second
    assert len(resolve.asked) == 1, resolve.asked
    assert second.closed_cases == first.closed_cases


def test_passing_checker_tests_report_closed_cases_on_refix_and_pass(repaired: _Lane) -> None:
    repaired.book(run=(1,))
    refixed = repaired.drive(_Agent(repaired.repo, built=""))

    repaired.book()
    passed = repaired.drive(_Agent(repaired.repo, built=""))

    assert refixed.status == "refix" and len(refixed.closed_cases) == 1, refixed
    assert passed.status == "passed" and passed.closed_cases == refixed.closed_cases, passed


def test_a_restored_checker_test_is_not_persisted_in_accepted_hashes(
    repaired: _Lane, resolve: _Resolve
) -> None:
    repaired.book(run=(1,))
    agent = _Agent(repaired.repo, built="")
    agent.build(TEST_FILE, TEST_TEXT.replace("False", "True"))
    resolve.on_ask = lambda: agent.build(TEST_FILE, TEST_TEXT)

    first = repaired.drive(agent)
    assert first.status == "refix", first
    assert len(resolve.asked) == 1, resolve.asked
    record = stored_check(str(_spec_dir()))
    assert record is not None and not record.accepted_hashes, record

    resolve.on_ask = None
    repaired.book()
    agent.build(TEST_FILE, TEST_TEXT.replace("False", "True"))
    second = repaired.drive(_Agent(repaired.repo, built=""))

    assert second.status == "passed", second
    assert len(resolve.asked) == 2, resolve.asked
