"""The commit a person names as the start of a change."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

from workhorse_workflows.coder.run_branch.story_base import named_start, story_base

Git = Callable[..., subprocess.CompletedProcess[str]]


def _commit(git: Git, repo: Path, name: str) -> str:
    (repo / name).write_text(f"{name}\n", encoding="utf-8")
    git(repo, "add", name)
    git(repo, "commit", "-qm", f"feat: add {name}")
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def test_a_short_name_of_a_commit_the_branch_holds_is_the_start(repo: Path, git: Git) -> None:
    sha = _commit(git, repo, "one.txt")
    _commit(git, repo, "two.txt")

    assert named_start(repo, sha[:10]) == sha
    assert story_base(repo, (), sha[:10]) == sha


def test_a_commit_of_another_branch_is_no_start(repo: Path, git: Git) -> None:
    home = git(repo, "branch", "--show-current").stdout.strip()
    git(repo, "switch", "-qc", "topic/other")
    sha = _commit(git, repo, "other.txt")
    git(repo, "switch", "-q", home)

    assert named_start(repo, sha) == ""
    assert named_start(repo, "nothing-here") == ""
    assert named_start(repo, "") == ""
