"""The owner end to end: an approved milestone goes to authored through two splits and two judges."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from _milestones import milestone_folder, write_milestone
from author._scripted import Writer
from ostler import doctor
from workhorse import gates
from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow import park as pyflow_park
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.author.milestone_line import artifacts
from workhorse_workflows.author.milestone_line.milestone_line import Author
from workhorse_workflows.kit import commit_paths, open_repo
from workhorse_workflows.kit.paths import artifacts_root, ostler_for

DEFECT = {"kind": "wrong", "breaks": "R1", "target": "epic epic-a", "repair": "say what changes"}
BLANK = {"kind": "wrong", "breaks": "", "target": "epic epic-a", "repair": "a taste"}

Drive = Callable[..., object]


class Human:
    """An operator who writes the answer under the question, as a person does on the gate."""

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.gates: list[str] = []

    def __call__(self, path: Path, **kwargs: Any) -> None:
        text = path.read_text(encoding="utf-8")
        self.gates.append(text)
        path.write_text(f"{gates.set_status(text, 'ANSWERED').rstrip()}\n\n{self.answer}\n", encoding="utf-8")


def _status(repo: Path) -> str:
    text = (milestone_folder(repo) / "milestone.md").read_text(encoding="utf-8")
    return next(line for line in text.splitlines() if line.startswith("status:"))


def test_a_milestone_goes_to_authored(repo: Path, env: Callable[..., RunEnv], drive_flow: Drive) -> None:
    write_milestone(repo, journeys=4)
    agent = Writer()
    drive_flow(Author(), env(), agent)
    assert _status(repo) == "status: authored"
    assert agent.counts["write-epics"] == 1
    assert agent.counts["rework-epics"] == 1
    assert agent.counts["write-stories"] == 2
    assert agent.counts["rework-stories"] == 1
    milestone = ostler_for(str(repo)).reload().graph.milestone_by_name("account-access")
    assert milestone is not None
    assert milestone.epics == ["epic-a", "epic-b"]
    assert not open_repo(artifacts_root()).is_dirty(untracked_files=True)


def test_a_defect_that_names_nothing_sends_nothing_back(
    repo: Path, env: Callable[..., RunEnv], drive_flow: Drive
) -> None:
    write_milestone(repo, journeys=4)
    agent = Writer({"read-epics": [[BLANK]], "read-stories": [[BLANK]]})
    drive_flow(Author(), env(), agent)
    assert agent.counts["rework-epics"] == 1
    assert agent.counts["read-epics"] == 1
    assert agent.counts["rework-stories"] == 1


def test_a_defect_that_names_a_line_sends_the_epics_back(
    repo: Path, env: Callable[..., RunEnv], drive_flow: Drive
) -> None:
    write_milestone(repo, journeys=4)
    agent = Writer({"read-epics": [[DEFECT], []]})
    drive_flow(Author(), env(), agent)
    assert agent.counts["rework-epics"] == 2
    assert "say what changes" in agent.args_for("rework-epics")[-1]["defects"]


def test_a_fourth_entry_parks_on_the_gate_and_the_answer_resumes_the_split(
    repo: Path, env: Callable[..., RunEnv], drive_flow: Drive
) -> None:
    write_milestone(repo, journeys=4)
    agent = Writer({"read-epics": [[DEFECT], [DEFECT], []]})
    human = Human("Cover R1 in epic-a alone.")
    with patch.object(pyflow_park, "wait_for_answer", human):
        drive_flow(Author(), env(), agent)
    assert len(human.gates) == 1
    assert "say what changes" in human.gates[0]
    assert "Cover R1 in epic-a alone." in agent.args_for("rework-epics")[-1]["defects"]
    assert _status(repo) == "status: authored"


def test_a_dirty_artifacts_folder_after_a_handoff_fails_naming_the_subflow(
    repo: Path, env: Callable[..., RunEnv], drive_flow: Drive, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_milestone(repo, journeys=4)
    commit_paths(artifacts_root(), "milestone", ".")
    monkeypatch.setattr(artifacts, "commit_paths", lambda *args, **kwargs: False)
    with pytest.raises(WorkflowFailed, match="epic split left uncommitted changes"):
        drive_flow(Author(), env(), Writer())


class _Finding:
    severity = "error"
    code = "E1"
    epic = "epic-a"
    ref = "epic-a"
    message = "broken"


class _Report:
    findings = [_Finding()]


def test_a_milestone_check_error_fails_and_leaves_the_status_approved(
    repo: Path, env: Callable[..., RunEnv], drive_flow: Drive, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_milestone(repo, journeys=4)
    monkeypatch.setattr(doctor, "run", lambda *args, **kwargs: _Report())
    with pytest.raises(WorkflowFailed, match="broken"):
        drive_flow(Author(), env(), Writer())
    assert _status(repo) == "status: approved"


def test_a_named_milestone_is_written_while_another_stays_approved(
    repo: Path, env: Callable[..., RunEnv], drive_flow: Drive
) -> None:
    write_milestone(repo, journeys=4)
    other = write_milestone(repo, "second", journeys=4)
    drive_flow(Author(milestone="account-access"), env(), Writer())
    assert _status(repo) == "status: authored"
    assert "status: approved" in other.read_text(encoding="utf-8")
