"""A story's own review range: its first commit, and the repos that hold its work."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from workhorse.pyflow.engine import RunEnv

from coder.review.scripted import READ, ScriptedAgent, read
from coder.review.test_flow import commit, story_work
from workhorse_workflows.coder.review.review import Review

Drive = Callable[..., Any]
Env = Callable[..., RunEnv]
Git = Callable[..., Any]
Write = Callable[[Path, str], Path]


def test_a_story_is_read_from_its_own_first_commit(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git, write: Write
) -> None:
    api = workspace["api"]
    git(api, "reset", "-q", "--hard", "main")
    commit(git, write, api, "other", "OTHER-1")
    commit(git, write, api, "mine", story)
    agent = ScriptedAgent({READ: [read()]})

    drive_as(Review(work=story_work(story)), env(), agent)

    [first] = agent.args_for(READ)
    assert [(Path(r["path"]).name, r["base"] != "main") for r in first["repos"]] == [("api", True)], first


def test_a_repo_with_no_commit_of_the_story_and_a_clean_tree_is_left_out(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git, write: Write
) -> None:
    api = workspace["api"]
    git(api, "reset", "-q", "--hard", "main")
    commit(git, write, api, "mine", story)
    agent = ScriptedAgent({READ: [read()]})

    drive_as(Review(work=story_work(story)), env(), agent)

    [first] = agent.args_for(READ)
    assert [Path(r["path"]).name for r in first["repos"]] == ["api"], first
