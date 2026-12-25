"""A story on a shared branch starts after the last story before it, whatever unlabelled commits stand between them."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

from workhorse_workflows.coder.run_branch.story_base import story_base, story_change

Git = Callable[..., subprocess.CompletedProcess]
Commit = Callable[[Path, dict[str, str], str | None], str]


def test_a_commit_that_names_no_story_does_not_pull_an_earlier_story_in(
    repo: Path, commit_story: Commit, git: Git
) -> None:
    git(repo, "checkout", "-q", "-b", "milestone")
    commit_story(repo, {"book/first.py": "1\n"}, "acme-1")
    commit_story(repo, {"book/joined.py": "j\n"}, None)
    commit_story(repo, {"book/second.py": "2\n"}, "acme-2")
    before = git(repo, "rev-parse", "HEAD").stdout.strip()

    assert story_base(repo, ("acme-3",)) == before

    commit_story(repo, {"book/third.py": "3\n"}, "acme-3")
    assert story_change(repo, ("acme-3",)).files == ("book/third.py",)


def test_an_unlabelled_commit_after_the_last_story_stays_after_the_start(
    repo: Path, commit_story: Commit, git: Git
) -> None:
    git(repo, "checkout", "-q", "-b", "milestone")
    first = commit_story(repo, {"book/first.py": "1\n"}, "acme-1")
    commit_story(repo, {"book/loose.py": "l\n"}, None)
    commit_story(repo, {"book/second.py": "2\n"}, "acme-2")

    assert story_base(repo, ("acme-2",)) == first
