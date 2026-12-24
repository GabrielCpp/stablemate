"""A proven story's commits fold into one on the run's branch, and a rebase of that branch changes nothing about which ones."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

from workhorse_workflows.coder.run_branch.fold import record_tips, squash_story

Git = Callable[..., subprocess.CompletedProcess]
Commit = Callable[[Path, dict[str, str], str | None], str]
LOGGER = logging.getLogger("test.story_fold")
BRANCH = "milestone/acme"


def _stories(repo: Path, git: Git) -> list[str]:
    log = git(repo, "log", "--reverse", "--format=%(trailers:key=Story,valueonly,separator=%x2C)", BRANCH).stdout
    return [line for line in log.splitlines() if line]


def _fold(repo: Path, run_dir: Path) -> list[str]:
    folded = squash_story(
        LOGGER, story_id="acme-2", story_slug="second", branch=BRANCH, run_dir=str(run_dir), repo_dir=str(repo)
    )
    return folded.squashed


def test_a_story_folds_into_one_commit_after_its_branch_was_rebased(
    repo: Path, tmp_path: Path, commit_story: Commit, git: Git
) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    trunk = git(repo, "branch", "--show-current").stdout.strip()
    git(repo, "checkout", "-q", "-b", BRANCH)
    commit_story(repo, {"early.go": "e\n"}, "acme-2")
    commit_story(repo, {"one.go": "1\n"}, "acme-1")
    record_tips(LOGGER, story_id="acme-2", branch=BRANCH, run_dir=str(run_dir), repo_dir=str(repo))
    commit_story(repo, {"two.go": "2\n"}, "acme-2")
    commit_story(repo, {"three.go": "3\n"}, "acme-2")
    git(repo, "checkout", "-q", trunk)
    commit_story(repo, {"trunk.go": "t\n"}, "acme-9")
    git(repo, "checkout", "-q", BRANCH)
    git(repo, "rebase", "-q", trunk)

    assert _fold(repo, run_dir) == [repo.name]

    assert _stories(repo, git) == ["acme-9", "acme-2", "acme-1", "acme-2"]
    assert git(repo, "show", "--format=", "--name-only", BRANCH).stdout.split() == ["three.go", "two.go"]


def test_a_repository_the_story_never_touched_keeps_its_commits_after_a_rebase(
    repo: Path, tmp_path: Path, commit_story: Commit, git: Git
) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    trunk = git(repo, "branch", "--show-current").stdout.strip()
    git(repo, "checkout", "-q", "-b", BRANCH)
    commit_story(repo, {"one.go": "1\n"}, "acme-1")
    record_tips(LOGGER, story_id="acme-2", branch=BRANCH, run_dir=str(run_dir), repo_dir=str(repo))
    git(repo, "checkout", "-q", trunk)
    commit_story(repo, {"trunk.go": "t\n"}, "acme-9")
    git(repo, "checkout", "-q", BRANCH)
    git(repo, "rebase", "-q", trunk)

    assert _fold(repo, run_dir) == []
    assert _stories(repo, git) == ["acme-9", "acme-1"]
