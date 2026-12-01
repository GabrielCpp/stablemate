"""A story's own review: its range, a forced reviewer and a reading that fails without raising."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow.engine import RunEnv

from coder.review.scripted import (
    READ,
    VERIFY,
    ScriptedAgent,
    candidate,
    confirmed,
    failure,
    read,
    verified,
)
from workhorse_workflows.coder.review.flow import Review

Drive = Callable[..., Any]
Env = Callable[..., RunEnv]
Git = Callable[..., Any]
Write = Callable[[Path, str], Path]


def commit(git: Git, write: Write, root: Path, name: str, story: str) -> str:
    write(root / name, f"package {name}\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", f"feat(api): add {name}\n\nStory: {story}")
    return git(root, "rev-parse", "HEAD").stdout.strip()


def test_a_story_without_a_base_is_read_from_its_own_first_commit(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git, write: Write
) -> None:
    """Another story's commits before it on the branch are not the story's change."""
    api = workspace["api"]
    git(api, "reset", "-q", "--hard", "main")
    foreign = commit(git, write, api, "other", "OTHER-1")
    commit(git, write, api, "mine", story)
    agent = ScriptedAgent({READ: [read()]})

    report = drive_as(Review(story=story), env(), agent, cli="codex")

    assert [(Path(r.path).name, r.base) for r in report.reviewed] == [("api", foreign)], report.reviewed


def test_a_repo_with_no_commit_of_the_story_and_a_clean_tree_is_left_out(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git, write: Write
) -> None:
    """`web` holds none of the story's work, so only `api` is read."""
    api = workspace["api"]
    git(api, "reset", "-q", "--hard", "main")
    commit(git, write, api, "mine", story)
    agent = ScriptedAgent({READ: [read()]})

    report = drive_as(Review(story=story), env(), agent, cli="codex")

    assert [Path(r.path).name for r in report.reviewed] == ["api"], report.reviewed


def test_a_story_with_no_commit_and_no_change_anywhere_reads_nothing(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git
) -> None:
    """A story whose work is not in the tree is reported as nothing to review."""
    git(workspace["api"], "reset", "-q", "--hard", "main")

    report = drive_as(Review(story=story), env(), ScriptedAgent({}), cli="codex")

    assert report.status == "nothing", report


def test_a_reviewer_named_on_claude_forces_the_brief_with_no_shortfall(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """A run that names the reviewer asked for it, so nothing was weaker than ranked."""
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [verified(confirmed(1))]})

    report = drive_as(
        Review(base="main", reviewer="stablemate-brief"), env(), agent, cli="claude"
    )

    assert report.reviewer == "stablemate-brief", report
    assert report.shortfalls == [], report
    assert agent.args_for(READ)[0]["reviewer_kind"] == "brief"


def test_an_unknown_reviewer_raises_and_lists_the_names_of_the_cli(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """A mistyped name is a mistake, not a fall to the next rank."""
    with pytest.raises(WorkflowFailed) as raised:
        drive_as(Review(base="main", reviewer="nope"), env(), ScriptedAgent({}), cli="claude")

    assert "claude-code-review" in str(raised.value), raised.value
    assert "stablemate-brief" in str(raised.value), raised.value


def test_a_reading_that_fails_returns_unread_without_raising_when_not_strict(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """A caller that decides for itself gets the report, not an exception."""
    agent = ScriptedAgent({READ: [failure(), failure()]})
    run_env = env()

    report = drive_as(Review(base="main", strict=False), run_env, agent)

    assert report.status == "unread", report
