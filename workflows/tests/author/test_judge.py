"""Judge: the check finds what needs no turn, and the read turn changes nothing."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from _milestones import write_milestone
from author._scripted import Drive, Env, Writer, write_epic, write_story
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.author.epic_split.value import Epic, Epics
from workhorse_workflows.author.judge.judge import Judge
from workhorse_workflows.author.judge.value import Report, StoriesSplit
from workhorse_workflows.author.story_split.value import Story
from workhorse_workflows.kit.paths import artifacts_root



def _epic(eid: str, *lines: str) -> Epic:
    return Epic(id=eid, title=eid, change="It changes.", lines=list(lines))


class Strays(Writer):
    def read_epics(self) -> dict[str, Any]:
        (artifacts_root() / "stray.txt").write_text("x", encoding="utf-8")
        return {"defects": []}


def _breaks(report: Report) -> list[str]:
    return [d.breaks for d in report.defects]


def test_an_uncovered_request_line_is_a_defect_and_the_read_turn_is_skipped(
    repo: Path, env: Env, drive_flow: Drive
) -> None:
    write_milestone(repo, journeys=4)
    agent = Writer()
    report = drive_flow(Judge(split=Epics(epics=[_epic("epic-a", "R1")])), env(), agent)
    assert _breaks(report) == ["R2"]
    assert report.defects[0].kind == "missing"
    assert agent.calls == []


def test_an_epic_naming_no_line_is_a_defect(repo: Path, env: Env, drive_flow: Drive) -> None:
    write_milestone(repo, journeys=4)
    report = drive_flow(Judge(split=Epics(epics=[_epic("epic-a", "R1", "R2"), _epic("epic-b")])), env(), Writer())
    assert any(d.target == "epic epic-b" and d.breaks == "I1" for d in report.defects)


def test_a_thin_split_is_a_defect(repo: Path, env: Env, drive_flow: Drive) -> None:
    write_milestone(repo, journeys=1)
    report = drive_flow(Judge(split=Epics(epics=[_epic("epic-a", "R1"), _epic("epic-b", "R2")])), env(), Writer())
    assert _breaks(report) == ["Epic Split"]


def test_a_story_shape_fault_is_a_defect(repo: Path, env: Env, drive_flow: Drive) -> None:
    write_milestone(repo, journeys=4)
    write_epic("epic-a", ["R1"])
    write_story("epic-a", "one", ["R1"], shaped=False)
    story = Story(id="one", title="one", path=str(artifacts_root() / "epics/epic-a/stories/one/story.md"), lines=["R1"])
    agent = Writer()
    report = drive_flow(Judge(split=StoriesSplit(epic=_epic("epic-a", "R1"), stories=[story])), env(), agent)
    assert _breaks(report) == ["Story Shape"]
    assert agent.calls == []


def test_a_clean_split_is_read_once_in_a_fresh_turn(repo: Path, env: Env, drive_flow: Drive) -> None:
    write_milestone(repo, journeys=4)
    agent = Writer()
    report = drive_flow(Judge(split=Epics(epics=[_epic("epic-a", "R1", "R2")])), env(), agent)
    assert report.defects == []
    assert agent.calls == ["read-epics"]


def test_a_read_turn_that_changed_a_file_fails_the_run(
    repo: Path, env: Env, drive_flow: Drive
) -> None:
    write_milestone(repo, journeys=4)
    with pytest.raises(WorkflowFailed, match="judge changed files: stray.txt"):
        drive_flow(Judge(split=Epics(epics=[_epic("epic-a", "R1", "R2")])), env(), Strays())


def test_the_judged_epic_and_its_stories_label_the_run() -> None:
    stories = [Story(id=sid, title=sid, path=f"/{sid}/story.md", lines=["R1"]) for sid in ("ACME-2", "ACME-3")]
    split = StoriesSplit(epic=_epic("ACME-1", "R1"), stories=stories)
    assert Judge(split=split).labels() == {"epic": "ACME-1", "stories": "ACME-2 ACME-3"}
    assert Judge(split=Epics(epics=[_epic("ACME-1", "R1")])).labels() == {}
