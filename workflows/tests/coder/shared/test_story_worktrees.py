"""A story runs in a worktree of its own branch and the operator's checkout is left as it was."""
from __future__ import annotations

import logging
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder.shared import branches, story_commit, worktree

Git = Callable[..., subprocess.CompletedProcess]

STORY = "STORY-1"


def _state(git: Git, repo: Path) -> tuple[str, str, str]:
    return (
        git(repo, "rev-parse", "HEAD").stdout,
        git(repo, "branch", "--show-current").stdout,
        git(repo, "status", "--porcelain", "-uall").stdout,
    )


def test_a_story_run_leaves_the_operator_checkout_on_its_branch(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    (planned / "notes.txt").write_text("mine\n", encoding="utf-8")
    before = _state(git, planned)

    opened = branches.open_story(logger, STORY, repo_dir=str(planned))

    assert _state(git, planned) == before
    assert opened.story_branch == f"story/{STORY}"
    assert Path(opened.worktree) != planned
    assert git(Path(opened.worktree), "branch", "--show-current").stdout.strip() == opened.story_branch


def test_the_story_branch_starts_at_the_epic_branch(planned: Path, logger: logging.Logger, git: Git) -> None:
    opened = branches.open_story(logger, STORY, repo_dir=str(planned))

    assert opened.epic_branch == "epic/EPIC-1"
    epic = git(planned, "rev-parse", opened.epic_branch).stdout
    assert git(planned, "rev-parse", opened.story_branch).stdout == epic
    assert epic == git(planned, "rev-parse", "main").stdout


def test_a_checkout_holding_the_story_branch_parks_the_run_on_a_question(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    git(planned, "branch", f"story/{STORY}")
    git(planned, "checkout", "-q", f"story/{STORY}")

    opened = branches.open_story(logger, STORY, repo_dir=str(planned))

    assert opened.held == str(planned)
    assert opened.worktree == ""
    assert str(planned) in branches.held_question([opened.held], opened.story_branch)


def test_a_story_stacks_on_a_requested_base_branch(planned: Path, logger: logging.Logger, git: Git) -> None:
    git(planned, "checkout", "-q", "-b", "feat/parent")
    (planned / "parent.py").write_text("x\n", encoding="utf-8")
    git(planned, "add", "-A")
    git(planned, "commit", "-qm", "add parent.py")
    parent = git(planned, "rev-parse", "HEAD").stdout
    git(planned, "checkout", "-q", "main")

    opened = branches.open_story(logger, STORY, repo_dir=str(planned), base_branch="feat/parent")

    assert git(planned, "rev-parse", opened.story_branch).stdout == parent
    assert (Path(opened.worktree) / "parent.py").is_file()
    assert git(planned, "branch", "--show-current").stdout.strip() == "main"


def test_a_story_refuses_an_unknown_base_branch(planned: Path, logger: logging.Logger) -> None:
    with pytest.raises(WorkflowFailed, match="feat/missing"):
        branches.open_story(logger, STORY, repo_dir=str(planned), base_branch="feat/missing")



def _farrier_that_writes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bin_dir = tmp_path / "farrier-bin"
    bin_dir.mkdir()
    stub = bin_dir / "farrier"
    stub.write_text('#!/bin/sh\nprintf "generated\\n" > "${3:-.}/Makefile"\n', encoding="utf-8")
    stub.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")


def test_a_fresh_worktree_whose_hook_generates_files_does_not_park_the_story(
    planned: Path,
    logger: logging.Logger,
    git: Git,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (planned / "agents.yml").write_text("library: x\n", encoding="utf-8")
    git(planned, "add", "agents.yml")
    git(planned, "commit", "-qm", "add agents.yml")
    _farrier_that_writes(tmp_path, monkeypatch)

    opened = branches.open_story(logger, STORY, repo_dir=str(planned))
    tree = Path(opened.worktree)
    snapshot = worktree.snapshot_worktree_state(logger, roots=[str(tree)])
    (tree / "Makefile").write_text("generated\n", encoding="utf-8")
    verdict = story_commit.check_repos_clean(
        logger, preexisting=snapshot.entries, repo_dir=str(tree), roots=[str(tree)]
    )

    assert verdict.dirty == []


def test_the_artifacts_epic_branch_is_cut_when_the_epic_starts(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    artifacts = Path(os.environ["STABLEMATE_ARTIFACTS_DIR"])
    git(artifacts, "init", "-q", "-b", "main")
    git(artifacts, "add", "-A")
    git(artifacts, "commit", "-qm", "the planned epic")
    base = git(artifacts, "rev-parse", "HEAD").stdout

    opened = branches.open_story(logger, STORY, repo_dir=str(planned))

    assert git(artifacts, "rev-parse", opened.epic_branch).stdout == base
    assert git(planned, "rev-parse", opened.epic_branch).stdout == git(planned, "rev-parse", "main").stdout


def test_the_books_story_branch_starts_at_the_books_epic_branch(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    artifacts = Path(os.environ["STABLEMATE_ARTIFACTS_DIR"])
    git(artifacts, "init", "-q", "-b", "main")
    git(artifacts, "add", "-A")
    git(artifacts, "commit", "-qm", "the planned epic")
    git(artifacts, "checkout", "-q", "-b", "epic/EPIC-1")
    git(artifacts, "commit", "-q", "--allow-empty", "-m", "an earlier story merged")
    git(artifacts, "checkout", "-q", "main")
    epic = git(artifacts, "rev-parse", "epic/EPIC-1").stdout

    opened = branches.open_story(logger, STORY, repo_dir=str(planned))

    assert git(artifacts, "rev-parse", opened.story_branch).stdout == epic
