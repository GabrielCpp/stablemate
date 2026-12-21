"""The two write subflows: first write, rework, and the folder each may change."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from _milestones import write_milestone
from author._scripted import Drive, Env, Writer, write_epic, write_story
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.author.epic_split.epic_split import EpicSplit
from workhorse_workflows.author.epic_split.value import Epic
from workhorse_workflows.author.judge.value import Defect
from workhorse_workflows.author.request.value import Request, RequestLine
from workhorse_workflows.author.story_split.story_split import StorySplit
from workhorse_workflows.kit.paths import artifacts_root

REQUEST = Request(lines=[RequestLine(id="R1", text="one"), RequestLine(id="R2", text="two")], decisions=[], tradeoffs=[])
DEFECT = Defect(kind="missing", breaks="R2", target="the split", repair="cover R2 in an epic")


class Reversed(Writer):
    def write_epics(self) -> dict[str, Any]:
        super().write_epics()
        self.rework_epics()
        return {"epics": ["epic-b", "epic-a"]}


class Strays(Writer):
    def write_epics(self) -> dict[str, Any]:
        (artifacts_root() / "stray.txt").write_text("x", encoding="utf-8")
        return super().write_epics()

    def write_stories(self) -> dict[str, Any]:
        (artifacts_root() / "stray.txt").write_text("x", encoding="utf-8")
        return super().write_stories()


def test_the_first_write_returns_the_epics_in_coding_order(
    repo: Path, env: Env, drive_flow: Drive
) -> None:
    write_milestone(repo, journeys=4)
    done = drive_flow(EpicSplit(request=REQUEST), env(), Reversed())
    assert [e.id for e in done.epics] == ["epic-b", "epic-a"]
    assert done.epics[0].lines == ["R2"]


def test_a_rework_hands_the_defects_to_the_turn(repo: Path, env: Env, drive_flow: Drive) -> None:
    write_milestone(repo, journeys=4)
    agent = Writer()
    drive_flow(EpicSplit(request=REQUEST), env(), agent)
    drive_flow(EpicSplit(request=REQUEST, defects=[DEFECT]), env(name="again"), agent)
    assert agent.calls == ["write-epics", "rework-epics"]
    assert "cover R2 in an epic" in agent.args_for("rework-epics")[0]["defects"]


def test_an_epic_turn_that_changed_a_file_outside_its_folder_fails_the_run(
    repo: Path, env: Env, drive_flow: Drive
) -> None:
    write_milestone(repo, journeys=4)
    with pytest.raises(WorkflowFailed, match="epic split changed files outside"):
        drive_flow(EpicSplit(request=REQUEST), env(), Strays())


def _epic_on_disk(repo: Path) -> Epic:
    write_milestone(repo, journeys=4, epics=["epic-a"])
    write_epic("epic-a", ["R1"])
    return Epic(id="epic-a", title="Epic epic-a", change="The holder gets epic-a.", lines=["R1"])


def test_the_story_write_returns_the_stories(repo: Path, env: Env, drive_flow: Drive) -> None:
    epic = _epic_on_disk(repo)
    done = drive_flow(StorySplit(epic=epic), env(), Writer())
    assert [s.id for s in done.stories] == ["epic-a-one"]
    assert done.stories[0].lines == ["R1"]


def test_a_story_rework_hands_the_defects_to_the_turn(
    repo: Path, env: Env, drive_flow: Drive
) -> None:
    epic = _epic_on_disk(repo)
    write_story("epic-a", "epic-a-one", ["R1"], shaped=False)
    agent = Writer()
    drive_flow(StorySplit(epic=epic, defects=[DEFECT]), env(), agent)
    assert agent.calls == ["rework-stories"]
    assert "cover R2 in an epic" in agent.args_for("rework-stories")[0]["defects"]


def test_a_story_turn_that_changed_a_file_outside_its_folder_fails_the_run(
    repo: Path, env: Env, drive_flow: Drive
) -> None:
    epic = _epic_on_disk(repo)
    with pytest.raises(WorkflowFailed, match="story split changed files outside"):
        drive_flow(StorySplit(epic=epic), env(), Strays())


def test_the_story_split_labels_its_run_with_the_epic() -> None:
    epic = Epic(id="ACME-1", title="One", change="It changes.", lines=["R1"])
    assert StorySplit(epic=epic).labels() == {"epic": "ACME-1"}
