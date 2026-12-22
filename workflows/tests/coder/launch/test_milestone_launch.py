"""A run delivers one milestone: which one a launch takes, what holds it back, and two at once on one repository."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from _milestones import write_launch_milestone
from _stacked import Hub, _beat
from _workspace import Workspace
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder.launch.rule import check_launch
from workhorse_workflows.coder.run_branch.branch import open_story

Git = Callable[..., subprocess.CompletedProcess]
FEATURE, DEBT = "0001-launch", "0002-one-date-parser"


def _launch(stack: Workspace, milestone: str = "", **more: str) -> Any:
    return check_launch(
        logging.getLogger("test.launch"), milestone=milestone, repo_dir=str(stack.api), workspace="acme", **more
    )


def test_the_only_authored_milestone_needs_no_name(stack: Workspace) -> None:
    write_launch_milestone(stack.api, "EPIC-1", name=FEATURE)
    write_launch_milestone(stack.api, "EPIC-2", name=DEBT, status="proposed")

    found = _launch(stack)

    assert (found.milestone, found.branch) == (FEATURE, "milestone/MS-0001")


def test_two_authored_milestones_need_a_name_and_the_refusal_lists_them(stack: Workspace) -> None:
    write_launch_milestone(stack.api, "EPIC-1", name=FEATURE)
    write_launch_milestone(stack.api, "EPIC-2", name=DEBT)

    with pytest.raises(WorkflowFailed, match=f"{FEATURE}.*{DEBT}"):
        _launch(stack)

    assert _launch(stack, DEBT).branch == "milestone/MS-0002"


def test_a_second_milestone_launches_while_the_first_is_alive_on_the_same_repository(
    stack: Workspace, logger: logging.Logger, tmp_path: Path, hub: Hub
) -> None:
    write_launch_milestone(stack.api, "EPIC-1", name=FEATURE)
    write_launch_milestone(stack.api, "EPIC-2", name=DEBT)
    first = tmp_path / "runs" / "coder-feature"
    _beat(first, pid=1, age=5)
    one = open_story(
        logger, "", repo_dir=str(stack.api), workspace="acme", branch="milestone/MS-0001", run_dir=str(first)
    )

    second = _launch(stack, DEBT, run_dir=str(tmp_path / "runs" / "coder-debt"))
    two = open_story(logger, "", repo_dir=str(stack.api), workspace="acme", branch=second.branch)

    assert one.worktree != two.worktree
    with pytest.raises(WorkflowFailed, match="coder-feature is still working"):
        _launch(stack, FEATURE, run_dir=str(tmp_path / "runs" / "coder-again"))


def test_a_milestone_waits_for_the_one_it_depends_on_unless_it_is_stacked_on_its_branch(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub
) -> None:
    write_launch_milestone(stack.api, "EPIC-1", name=FEATURE)
    write_launch_milestone(stack.api, "EPIC-2", name=DEBT, extra=f"dependsOn:\n- {FEATURE}\n")

    with pytest.raises(WorkflowFailed, match=f"{DEBT} depends on {FEATURE}"):
        _launch(stack, DEBT)

    open_story(logger, "", repo_dir=str(stack.api), workspace="acme", branch="milestone/MS-0001")
    git(stack.api, "push", "-q", "origin", "milestone/MS-0001")
    hub.open(stack.api, "milestone/MS-0001", git(stack.api, "rev-parse", "milestone/MS-0001").stdout.strip())
    assert _launch(stack, DEBT, base_branch="milestone/MS-0001").parent == "milestone/MS-0001"
