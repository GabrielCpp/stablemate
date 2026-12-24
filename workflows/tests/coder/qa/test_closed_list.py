"""The pass after a repair: it replays the books and the checker's tests, and checks no story twice."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from coder.qa.test_base_play import _BasedLane, based
from coder.qa.test_flow import _add_web_book, _Agent, _spec_dir, _unmet, book, lane, stack

__all__ = ["based", "book", "lane", "stack"]


@pytest.fixture
def repaired(based: _BasedLane) -> _BasedLane:
    """The lane after a first pass sent its story back and the builder repaired it."""
    based.book()
    agent = _unmet(based.repo)
    result = based.drive(agent)
    assert result.status == "refix", result
    agent.build("fixed.txt")
    return based


def test_the_pass_after_a_repair_replays_the_books_with_no_agent_turn(repaired: _BasedLane) -> None:
    """A check on every pass can find one more thing each time, and a story then never ends."""
    scripted = repaired.book()
    agent = _Agent(repaired.repo, built="")

    result = repaired.drive(agent)

    assert result.status == "passed", result
    assert agent.calls == [], agent.calls
    assert len(scripted.argv["run"]) == 1, scripted.argv["run"]


def test_every_book_is_checked_before_any_is_played(
    repaired: _BasedLane, git: Callable[..., CompletedProcess[str]], write: Callable[[Path, str], Path]
) -> None:
    """A red second book found after the first book's plays throws those plays away."""
    _add_web_book(repaired.repo, git, write)
    scripted = repaired.book(changed={"services.web": "## Stale elements\n- Home: web/page.tsx (1 commits: abc1234)\n"}, check=(0, 1))

    result = repaired.drive(_Agent(repaired.repo, built=""))

    assert result.status == "refix", result
    assert "ostler book check services.web" in result.problems[0], result.problems
    assert scripted.argv["run"] == [], scripted.argv["run"]


def test_a_play_still_red_after_the_repair_goes_back_to_the_developer(repaired: _BasedLane) -> None:
    repaired.book(run=(1,), reports={1: "# api\n\n## FAIL Share a list\n\n- 500\n"})
    agent = _Agent(repaired.repo, built="")

    result = repaired.drive(agent)

    assert result.status == "refix", result
    assert agent.calls == [], agent.calls
    assert "ostler book run services.api" in result.problems[0], result.problems


def test_changed_criteria_have_the_story_checked_again(repaired: _BasedLane) -> None:
    """The kept check judged other promises, so nobody has judged the new ones."""
    story = next(_spec_dir().parent.glob("story.md"))
    story.write_text(story.read_text(encoding="utf-8").replace("- the thing is fast", "- the thing is small"), encoding="utf-8")
    repaired.book()
    agent = _Agent(repaired.repo, built="")

    result = repaired.drive(agent)

    assert result.status == "passed", result
    assert agent.calls == ["qa-check"], agent.calls
    assert agent.args[0]["criteria"] == ["the thing exists", "the thing is small"], agent.args[0]["criteria"]
