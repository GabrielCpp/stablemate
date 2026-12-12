"""Composition tests for the `replan` flow."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from _fakes import ScriptedAgent
from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow.engine import RunEnv

from coder.dev.conftest import ResolveStandIn
from coder.book_story import EPIC_MD
from coder.spec.test_flow import EPIC, OPERATOR_ANSWER, work
from workhorse_workflows.coder.replan.replan import Replan
from workhorse_workflows.coder.replan import replan as replan_module
from workhorse_workflows.coder.work_item import work as listing

NOTE = "the deploy target does not exist"


class _Agent(ScriptedAgent):
    def __init__(self, root: Path, *statuses: str, files: dict[str, str] | None = None) -> None:
        super().__init__({"replan-epic": [{"status": status, "notes": "what the turn left undecided"} for status in statuses or ("done",)]})
        self.root = root
        self.files = files or {}

    def react(self, node: Any, reply: dict[str, Any]) -> None:
        if reply["status"] != "done":
            return
        epic = self.root / "epics" / EPIC / "epic.md"
        epic.write_text(epic.read_text(encoding="utf-8") + "\nRewritten.\n", encoding="utf-8")
        for name, text in self.files.items():
            target = self.root / "epics" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")


@pytest.fixture
def resolve(monkeypatch: pytest.MonkeyPatch) -> ResolveStandIn:
    stand_in = ResolveStandIn()
    stand_in.answer = OPERATOR_ANSWER
    monkeypatch.setattr(replan_module, "Resolve", stand_in.flow)
    return stand_in


def _status(root: Path) -> str:
    return subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _count(root: Path) -> int:
    return len(
        subprocess.run(["git", "log", "--format=%s"], cwd=root, check=True, capture_output=True, text=True)
        .stdout.splitlines()
    )


def test_a_done_turn_commits_the_rewritten_stories_and_leaves_a_clean_tree(
    docs: Path,
    alongside: Path,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    before = _count(docs)
    agent = _Agent(docs)

    result = drive_flow(Replan(work=work(NOTE)), env(), agent)

    assert result is None, result
    assert agent.calls == ["replan-epic"], agent.calls
    assert agent.args[0]["operator_context"] == NOTE, agent.args
    assert _count(docs) == before + 1, _count(docs)
    assert _status(docs) == "", _status(docs)


def test_a_file_dirty_before_the_run_stays_out_of_the_commit(
    docs: Path,
    alongside: Path,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    (docs / "scratch.txt").write_text("not this run's\n", encoding="utf-8")

    drive_flow(Replan(work=work(NOTE)), env(), _Agent(docs))

    assert _status(docs) == "?? scratch.txt", _status(docs)


def test_a_blocked_turn_asks_resolve_and_the_next_turn_carries_the_answer(
    docs: Path,
    alongside: Path,
    resolve: ResolveStandIn,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    agent = _Agent(docs, "blocked", "done")

    drive_flow(Replan(work=work(NOTE)), env(), agent)

    (asked,) = resolve.asked
    assert asked.note == "what the turn left undecided", asked
    assert [turn["operator_context"] for turn in agent.args] == [NOTE, OPERATOR_ANSWER]
    assert _status(docs) == "", _status(docs)


def test_a_graph_ostler_refuses_fails_the_run_with_its_message(
    docs: Path,
    alongside: Path,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    story = (docs / "epics" / EPIC / "stories" / "STORY-1" / "story.md").read_text(encoding="utf-8")
    files = {
        f"{EPIC}/epic.md": EPIC_MD + "\n### STORY-2\n\n- title: Story Two\n",
        f"{EPIC}/stories/STORY-1/story.md": story.replace("(none)", "- Blocked by: STORY-2", 1).replace("Done", "Not Started"),
        f"{EPIC}/stories/STORY-2/story.md": story.replace("STORY-1", "STORY-2").replace("(none)", "- Blocked by: STORY-1", 1).replace("Done", "Not Started"),
    }

    with pytest.raises(WorkflowFailed, match="has a dependency cycle"):
        drive_flow(Replan(work=work(NOTE)), env(), _Agent(docs, files=files))


def test_the_flow_never_touches_the_work_list(
    docs: Path,
    alongside: Path,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refiled(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("replan refiled the work list")

    monkeypatch.setattr(listing, "amend", refiled)

    drive_flow(Replan(work=work(NOTE)), env(), _Agent(docs))
