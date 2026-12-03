"""A story that passes merges into its epic branch with a merge commit, and one that waits on an unmerged story is refused."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder.shared import branches, merges

Git = Callable[..., subprocess.CompletedProcess]

STORY = "STORY-1"
SECOND = "STORY-2"


def _work(git: Git, tree: Path, filename: str, text: str = "x\n") -> None:
    (tree / filename).write_text(text, encoding="utf-8")
    git(tree, "add", "-A")
    git(tree, "commit", "-qm", f"add {filename}")


def _merges(git: Git, repo: Path, branch: str) -> list[str]:
    return git(repo, "log", "--merges", "--format=%s", branch).stdout.splitlines()


def test_a_passed_story_merges_into_its_epic_branch_with_a_merge_commit(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    opened = branches.open_story(logger, STORY, repo_dir=str(planned))
    _work(git, Path(opened.worktree), "one.py")

    outcome = merges.merge_story(logger, STORY, repo_dir=opened.worktree)

    assert outcome.merged == [planned.name]
    assert _merges(git, planned, opened.epic_branch) == ["One"]
    assert "Story: STORY-1" in git(planned, "log", "-1", "--format=%B", opened.epic_branch).stdout
    assert git(planned, "branch", "--show-current").stdout.strip() == "main"
    assert not (planned / "one.py").exists()


def test_a_story_with_nothing_new_makes_no_merge_commit(planned: Path, logger: logging.Logger, git: Git) -> None:
    opened = branches.open_story(logger, STORY, repo_dir=str(planned))
    _work(git, Path(opened.worktree), "one.py")
    merges.merge_story(logger, STORY, repo_dir=opened.worktree)

    again = merges.merge_story(logger, STORY, repo_dir=opened.worktree)

    assert again.merged == []
    assert _merges(git, planned, opened.epic_branch) == ["One"]


def test_a_relaunch_continues_the_story_branch(planned: Path, logger: logging.Logger, git: Git) -> None:
    first = branches.open_story(logger, STORY, repo_dir=str(planned))
    _work(git, Path(first.worktree), "one.py")
    merges.merge_story(logger, STORY, repo_dir=first.worktree)

    second = branches.open_story(logger, STORY, repo_dir=str(planned))
    _work(git, Path(second.worktree), "more.py")
    merges.merge_story(logger, STORY, repo_dir=second.worktree)

    assert second.worktree == first.worktree
    assert _merges(git, planned, first.epic_branch) == ["One", "One"]


def test_a_merge_conflict_is_aborted_and_names_its_files(planned: Path, logger: logging.Logger, git: Git) -> None:
    opened = branches.open_story(logger, STORY, repo_dir=str(planned))
    _work(git, Path(opened.worktree), "shared.py", "story\n")
    epic_tree = Path(merges.epic_worktree(planned, opened.epic_branch))
    _work(git, epic_tree, "shared.py", "epic\n")

    outcome = merges.merge_story(logger, STORY, repo_dir=opened.worktree)

    assert outcome.merged == []
    assert outcome.conflicts == {planned.name: ["shared.py"]}
    assert git(epic_tree, "status", "--porcelain").stdout == ""
    assert _merges(git, planned, opened.epic_branch) == []


def test_a_story_launch_naming_an_unmerged_dependency_is_refused_at_once(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    first = branches.open_story(logger, STORY, repo_dir=str(planned))
    _work(git, Path(first.worktree), "one.py")

    with pytest.raises(WorkflowFailed, match=f"story {SECOND} waits on {STORY}.*epic/EPIC-1"):
        merges.check_dependencies(logger, SECOND, repo_dir=str(planned))

    assert git(planned, "branch", "--list", f"story/{SECOND}").stdout == ""


def test_a_story_launch_passes_once_its_dependency_is_merged(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    first = branches.open_story(logger, STORY, repo_dir=str(planned))
    _work(git, Path(first.worktree), "one.py")
    merges.merge_story(logger, STORY, repo_dir=first.worktree)

    merges.check_dependencies(logger, SECOND, repo_dir=str(planned))


def test_a_merged_story_loses_its_worktree_and_keeps_its_branch(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    opened = branches.open_story(logger, STORY, repo_dir=str(planned))
    tree = Path(opened.worktree)
    _work(git, tree, "one.py")
    (tree / "generated.txt").write_text("untracked\n", encoding="utf-8")

    merges.merge_story(logger, STORY, repo_dir=opened.worktree)

    assert not tree.exists()
    assert git(planned, "branch", "--list", opened.story_branch).stdout.strip() != ""
    assert str(tree) not in git(planned, "worktree", "list").stdout


def test_a_story_that_did_not_merge_keeps_its_worktree(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    opened = branches.open_story(logger, STORY, repo_dir=str(planned))
    tree = Path(opened.worktree)
    _work(git, tree, "one.py", "mine\n")
    epic_tree = Path(merges.epic_worktree(planned, opened.epic_branch))
    _work(git, epic_tree, "one.py", "theirs\n")

    outcome = merges.merge_story(logger, STORY, repo_dir=opened.worktree)

    assert outcome.conflicts
    assert tree.is_dir()
