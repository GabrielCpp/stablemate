"""The pass after a repair: it replays the cases the first pass wrote, and adds none, so a story's proof can end."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from subprocess import CompletedProcess
from typing import Any

import pytest
from workhorse.templates import render

from coder.qa.test_base_play import _BasedLane, based
from coder.qa.test_flow import REVIEWED, _add_web_book, _Agent, _module_of, _spec_dir, book, lane, stack
from workhorse_workflows.coder.role import role

__all__ = ["based", "book", "lane", "stack"]

UNMET = {
    "verdicts": [
        {"criterion": 1, "verdict": "unmet", "evidence": "the thing is missing", "target": "acme/x.go:1", "repair": "make it"},
        REVIEWED["verdicts"][1],
    ]
}
JOURNEY = "class {name}(Journey):\n    pass\n"


@pytest.fixture
def repaired(based: _BasedLane) -> _BasedLane:
    """The lane after a first pass sent its story back to the developer."""
    based.book()
    result = based.drive(_Agent(based.repo, reviews=(UNMET,)))
    assert result.status == "refix", result
    return based


class _Writer(_Agent):
    """A book seat that writes the given source to its file, one per turn."""

    def __init__(self, repo: Path, *sources: str, **kwargs: Any) -> None:
        super().__init__(repo, **kwargs)
        self.sources = sources

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        answer = super().__call__(node, ctx, *args, **kwargs)
        if Path(node.prompt).stem == "qa-book":
            source = self.sources[min(len(self.calls), len(self.sources)) - 1]
            (self.repo / self.folder / self.touch).write_text(source, encoding="utf-8")
        return answer


def test_the_pass_after_a_repair_replays_the_list_with_no_writing_turn(repaired: _BasedLane) -> None:
    """A writing turn on every pass can add a case each time, and a story then goes back once per case somebody thinks of."""
    scripted = repaired.book()
    agent = _Agent(repaired.repo)

    result = repaired.drive(agent)

    assert result.status == "passed", result
    assert agent.calls == [], agent.calls
    assert len(scripted.argv["run"]) == 1, scripted.argv["run"]
    assert agent.review_args[0]["list_closed"] is True, agent.review_args[0]


def test_every_book_is_checked_before_any_is_played(
    repaired: _BasedLane, git: Callable[..., CompletedProcess[str]], write: Callable[[Path, str], Path]
) -> None:
    """A red second book found after the first book's plays throws those plays away, because the pass after the turn plays them again."""
    _add_web_book(repaired.repo, git, write)
    scripted = repaired.book(changed={"services.web": "## Stale elements\n- Home: web/page.tsx (1 commits: abc1234)\n"}, check=(0, 1, 0))
    agent = _Agent(repaired.repo)

    repaired.drive(agent)

    assert agent.calls == ["qa-book"], agent.calls
    assert "ostler book check services.web" in agent.args[0]["report"], agent.args[0]["report"]
    played = [_module_of(argv) for argv in scripted.argv["run"]]
    assert played.count("services.api") == 1, played


def test_a_listed_play_still_red_after_the_repair_goes_back_to_the_developer(repaired: _BasedLane) -> None:
    repaired.book(run=(1,), reports={1: "# api\n\n## FAIL Share a list\n\n- 500\n", 2: "# api\n\n## FAIL Share a list\n\n- 500\n"})
    finding = {"service": "api", "summary": "Share a list answers 500", "target": "acme/x.go:1", "repair": "answer 200"}
    agent = _Agent(repaired.repo, {"status": "findings", "findings": [finding]}, reviews=(UNMET,))

    result = repaired.drive(agent)

    assert result.status == "refix", result
    assert agent.calls == ["qa-book"], agent.calls
    assert "ostler book run services.api" in agent.args[0]["report"], agent.args[0]["report"]
    assert agent.args[0]["list_closed"] is True


def test_the_turn_a_failed_check_opens_reads_the_red_plays_the_last_pass_left(repaired: _BasedLane) -> None:
    """A turn that hears only of the check returns with the book's old mistakes, and the whole play then finds each one again."""
    left = _spec_dir() / "qa" / "book" / "journeys" / "api.md"
    left.parent.mkdir(parents=True, exist_ok=True)
    left.write_text("# api\n\n## FAIL Share a list\n\n- 500\n", encoding="utf-8")
    repaired.book(check=(1, 0))
    agent = _Agent(repaired.repo)

    result = repaired.drive(agent)

    assert result.status == "passed", result
    assert agent.calls == ["qa-book"], agent.calls
    report = agent.args[0]["report"]
    assert "ostler book check" in report and str(left) in report and "qa-review.md" in report, report


def test_a_last_pass_with_no_red_play_adds_nothing_to_the_failed_check(repaired: _BasedLane) -> None:
    repaired.book(check=(1, 0))
    agent = _Agent(repaired.repo)

    repaired.drive(agent)

    assert "the last play of these books" not in agent.args[0]["report"], agent.args[0]["report"]


def test_a_journey_added_to_a_closed_list_is_sent_back_before_it_is_played(repaired: _BasedLane) -> None:
    scripted = repaired.book(check=(1, 0))
    agent = _Writer(repaired.repo, JOURNEY.format(name="OddHostIsRefused"), "# repaired\n")

    result = repaired.drive(agent)

    assert result.status == "passed", result
    assert len(agent.args) == 2, agent.args
    assert "`OddHostIsRefused`" in agent.args[1]["report"], agent.args[1]["report"]
    assert len(scripted.argv["run"]) == 1, scripted.argv["run"]


def test_a_journey_moved_to_another_file_adds_nothing_to_the_list(
    repaired: _BasedLane, git: Callable[..., Any]
) -> None:
    held = repaired.repo / "services" / "api" / "journeys" / "existing.py"
    held.write_text(JOURNEY.format(name="ShareAList"), encoding="utf-8")
    git(repaired.repo, "commit", "-qam", "test: hold a journey")
    held.write_text("# moved\n", encoding="utf-8")
    repaired.book(check=(1, 0))
    agent = _Writer(repaired.repo, JOURNEY.format(name="ShareAList"))

    result = repaired.drive(agent)

    assert result.status == "passed", result
    assert len(agent.args) == 1, agent.args


def test_changed_criteria_open_the_list_again(repaired: _BasedLane) -> None:
    """The kept review judged other promises, so nobody has written the cases that prove the new ones."""
    story = next(_spec_dir().parent.glob("story.md"))
    story.write_text(story.read_text(encoding="utf-8").replace("- the thing is fast", "- the thing is small"), encoding="utf-8")
    repaired.book()
    agent = _Agent(repaired.repo)

    result = repaired.drive(agent)

    assert result.status == "passed", result
    assert agent.calls == ["qa-book"], agent.calls
    assert agent.args[0]["list_closed"] is False


@pytest.mark.parametrize("prompt", ["qa/prompts/qa-book.md", "qa/prompts/qa-review.md"])
def test_each_prompt_says_the_list_is_closed_only_when_it_is(repaired: _BasedLane, prompt: str) -> None:
    coder = Path(role.__file__).resolve().parent.parent
    repaired.book(check=(1, 0))
    agent = _Agent(repaired.repo)
    repaired.drive(agent)
    seen = (agent.args if "book" in prompt else agent.review_args)[0]

    assert "list of cases is closed" in render(prompt, seen, coder)
    assert "list of cases is closed" not in render(prompt, seen | {"list_closed": False}, coder)
