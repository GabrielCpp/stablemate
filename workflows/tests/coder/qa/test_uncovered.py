"""A story no service book covers: it passes alone only when its commits changed no product file."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from coder.qa.parked import _Parked, _Resolve
from coder.qa.test_flow import STORY, _Agent, _Book, _flow, _Stack, book, lane, stack
from workhorse_workflows.coder.qa import nodes as book_nodes
from workhorse_workflows.coder.work_item import Work

__all__ = ["book", "lane", "stack"]

Git = Callable[..., subprocess.CompletedProcess[str]]


@dataclass
class _Unbooked:
    """A lane whose only book is gone, with the flow driven over it."""

    repo: Path
    git: Git
    write: Callable[[Path, str], Path]
    scripted: _Book
    stack: _Stack
    resolve: _Resolve
    run: Callable[[_Agent], Any]
    agent: _Agent = field(init=False)

    def change(self, rel: str) -> None:
        self.write(self.repo / rel, "changed\n")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-qm", f"feat: change a file\n\nStory: {STORY}")

    def drive(self) -> Any:
        self.agent = _Agent(self.repo)
        return self.run(self.agent)

    def parks(self) -> Work:
        self.resolve.park = True
        with pytest.raises(_Parked):
            self.drive()
        (asked,) = self.resolve.asked
        return asked


@pytest.fixture
def unbooked(lane: Path, git: Git, request: pytest.FixtureRequest) -> _Unbooked:
    (lane / "services" / "api" / "service.py").unlink()
    git(lane, "commit", "-qam", "chore: drop the api book")
    drive_flow, env = request.getfixturevalue("drive_flow"), request.getfixturevalue("env")
    return _Unbooked(
        lane, git, request.getfixturevalue("write"), request.getfixturevalue("book")(), request.getfixturevalue("stack"),
        request.getfixturevalue("resolve"), lambda agent: drive_flow(_flow(), env(), agent),
    )


def test_a_story_that_changed_code_no_book_covers_is_asked_of_a_person(unbooked: _Unbooked) -> None:
    unbooked.change("src/users.py")

    asked = unbooked.parks()

    assert "src/users.py`" in asked.note and "nothing was played" in asked.note, asked
    assert unbooked.resolve.modes == ["operator"], unbooked.resolve.modes
    assert unbooked.agent.calls == [], unbooked.agent.calls


def test_the_answer_lets_the_story_pass_when_there_is_still_no_book(unbooked: _Unbooked) -> None:
    unbooked.change("src/users.py")

    result = unbooked.drive()

    assert result.status == "passed", result
    assert len(unbooked.resolve.asked) == 1, unbooked.resolve.asked


def test_a_story_with_no_commit_is_asked_of_a_person(unbooked: _Unbooked) -> None:
    asked = unbooked.parks()

    assert "no commit carries the story's trailer" in asked.note, asked


def test_a_story_that_changed_only_tool_output_passes_with_no_agent_turn_and_no_stack(
    unbooked: _Unbooked, monkeypatch: pytest.MonkeyPatch
) -> None:
    from workhorse_workflows.coder.qa import apps

    monkeypatch.setattr(apps, "not_product_roots", lambda repo_dir: [(unbooked.repo / "notes").resolve()])
    unbooked.change("notes/plan.md")

    result = unbooked.drive()

    assert (result.status, result.cases) == ("passed", [])
    assert unbooked.resolve.asked == [] and unbooked.agent.calls == []
    assert (unbooked.stack.targets, unbooked.stack.ensured, unbooked.stack.released) == (0, 0, 0)
    assert unbooked.scripted.argv["check"] == [] and unbooked.scripted.argv["run"] == []


@pytest.mark.parametrize(
    ("code", "said", "covers"),
    [(2, "services.api names what the code lost", ["api"]), (3, "", ["api"]), (2, "services.api is not verified: stamp it", []), (0, "", [])],
)
def test_a_book_that_cannot_be_read_against_the_story_is_covered_and_never_dropped(
    lane: Path, git: Git, write: Callable[[Path, str], Path], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
    code: int, said: str, covers: list[str],
) -> None:
    import logging

    write(lane / "src/users.py", "changed\n")
    git(lane, "add", "-A")
    git(lane, "commit", "-qm", f"feat: change a file\n\nStory: {STORY}")
    monkeypatch.setattr(book_nodes, "run_tool", lambda argv, **_: subprocess.CompletedProcess(argv, code, said, ""))

    found = book_nodes.covered_services(logging.getLogger("test"), [], repo_dir=str(lane), story_slug=STORY)

    assert found.services == covers, found
