"""A story waits only on what trunk, the base branch or the run's earlier stories already hold."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder.run_branch import branch
from workhorse_workflows.coder.launch import dependency

Git = Callable[..., subprocess.CompletedProcess]

STORY = "STORY-1"
SECOND = "STORY-2"


def _work(git: Git, tree: Path, filename: str, text: str = "x\n") -> None:
    (tree / filename).write_text(text, encoding="utf-8")
    git(tree, "add", "-A")
    git(tree, "commit", "-qm", f"add {filename}")


def test_a_story_naming_an_unlanded_dependency_is_refused_before_any_cut(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    first = branch.open_story(logger, STORY, repo_dir=str(planned))
    _work(git, Path(first.worktree), "one.py")

    with pytest.raises(WorkflowFailed, match=f"story {SECOND} waits on {STORY}"):
        dependency.check_dependencies(logger, SECOND, repo_dir=str(planned))

    assert git(planned, "branch", "--list", f"story/{SECOND}").stdout == ""


def test_a_dependency_whose_branch_is_in_trunk_passes(planned: Path, logger: logging.Logger, git: Git) -> None:
    first = branch.open_story(logger, STORY, repo_dir=str(planned))
    _work(git, Path(first.worktree), "one.py")
    git(planned, "merge", "-q", "--ff-only", first.story_branch)

    dependency.check_dependencies(logger, SECOND, repo_dir=str(planned))


def test_a_dependency_in_the_base_branch_passes(planned: Path, logger: logging.Logger, git: Git) -> None:
    first = branch.open_story(logger, STORY, repo_dir=str(planned))
    _work(git, Path(first.worktree), "one.py")

    dependency.check_dependencies(logger, SECOND, repo_dir=str(planned), base_branch=first.story_branch)


def test_a_base_branch_without_the_dependency_still_refuses(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    first = branch.open_story(logger, STORY, repo_dir=str(planned))
    _work(git, Path(first.worktree), "one.py")
    git(planned, "branch", "feat/other", "main")

    with pytest.raises(WorkflowFailed, match=f"waits on {STORY}"):
        dependency.check_dependencies(logger, SECOND, repo_dir=str(planned), base_branch="feat/other")


def test_a_dependency_earlier_in_the_run_passes(planned: Path, logger: logging.Logger) -> None:
    dependency.check_dependencies(logger, SECOND, repo_dir=str(planned), earlier=[STORY])


def test_a_dependency_missing_from_the_run_names_it(planned: Path, logger: logging.Logger) -> None:
    with pytest.raises(WorkflowFailed, match=f"waits on {STORY}"):
        dependency.check_dependencies(logger, SECOND, repo_dir=str(planned), earlier=[])
