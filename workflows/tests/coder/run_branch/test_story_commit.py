"""Committing a story's leftovers and stamping it passed."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from _epics import epics_root
from _workspace import Workspace, cut_run_worktrees
from workhorse_workflows.coder.run_branch import leftover, story_commit


EPIC = "EPIC-1"
SLUG = "STORY-1"
STORY_FOLDER = "stories/EPIC-1/STORY-1"
SPEC = "specs/STORY-1"

PLAN = """
from ostler_qa import Qa, scenario, target

app = target("app")


@scenario(target=app, mechanism="live", covers=["claim:1"], id="serves")
def serves(qa: Qa) -> None:
    qa.check("it serves", True)
"""


def _book(
    repo: Path,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> str:
    """A one-repo book with a cited file, a story folder and a plan, all committed; returns the spec dir."""
    spec = tmp_path / "artifacts" / SPEC
    write(spec / "qa_plan.py", PLAN)
    write(repo / "services" / "app" / "service.py", "SERVICE = 1\n")
    write(repo / "src" / "server.py", "def run():\n    return 1\n")
    write(repo / STORY_FOLDER / "story.md", "# story\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "seed")
    monkeypatch.chdir(repo)
    return str(spec)


def test_a_subflow_commits_what_it_wrote_and_leaves_what_was_dirty_before_it(
    repo: Path,
    logger: logging.Logger,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A person may start a subflow in their own checkout, so their unsaved edits stay theirs."""
    spec = _book(repo, write, git, monkeypatch, tmp_path)
    write(repo / "src" / "mine.py", "# the person's\n")
    before = leftover.snapshot_worktree_state(logger, repo_dir=str(repo))
    write(repo / "src" / "server.py", "def run():\n    return 2\n")

    result = story_commit.commit_leftovers(
        logger, story_slug=SLUG, spec_dir=spec, preexisting=before.entries, repo_dir=str(repo)
    )

    assert result.committed
    assert git(repo, "show", "--name-only", "--format=", "HEAD").stdout.split() == ["src/server.py"]
    assert git(repo, "status", "--porcelain").stdout.strip() == "?? src/mine.py"


def test_a_subflow_that_wrote_nothing_makes_no_commit(
    repo: Path,
    logger: logging.Logger,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    spec = _book(repo, write, git, monkeypatch, tmp_path)
    head = git(repo, "rev-parse", "HEAD").stdout

    result = story_commit.commit_leftovers(logger, story_slug=SLUG, spec_dir=spec, repo_dir=str(repo))

    assert not result.committed
    assert git(repo, "rev-parse", "HEAD").stdout == head


STORY_FILE = """---
id: STORY-1
type: story
services: [api]
---

# Story One

## Implementation Status

- **Status**: Done
"""


def test_stamp_story_passed_in_mode_b_marks_the_story_in_the_book_worktree_leaving_trunk_untouched(
    workspace: Workspace,
    tmp_path: Path,
    logger: logging.Logger,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
) -> None:
    trunk_story = write(epics_root() / EPIC / "stories" / SLUG / "story.md", STORY_FILE)
    write(epics_root() / EPIC / "epic.md", f"---\ntitle: Epic One\nstatus: active\n---\n\n# Epic One\n\n## Stories\n\n### {SLUG}\n\n- title: Story One\n")
    git(workspace.artifacts, "add", "-A")
    git(workspace.artifacts, "commit", "-qm", "seed epic and story")
    trees = cut_run_worktrees(workspace, tmp_path / "trees", "run/coder-t", git)
    branch_story = trees.artifacts / "epics" / EPIC / "stories" / SLUG / "story.md"

    result = story_commit.stamp_story_passed(
        logger,
        epic=EPIC,
        story_slug=SLUG,
        story_id=SLUG,
        story_path=str(trunk_story),
        repo_dir=str(trees.api),
    )

    assert result.stamped
    assert "QA passed" in branch_story.read_text(encoding="utf-8")
    assert "QA passed" not in trunk_story.read_text(encoding="utf-8")
    assert git(workspace.artifacts, "status", "--porcelain").stdout.strip() == ""
    assert git(trees.artifacts, "status", "--porcelain").stdout.strip() == ""

    taken_back = story_commit.unstamp_story(
        logger,
        epic=EPIC,
        story_slug=SLUG,
        story_id=SLUG,
        story_path=str(trunk_story),
        repo_dir=str(trees.api),
    )

    assert taken_back.stamped
    assert "QA passed" not in branch_story.read_text(encoding="utf-8")
    assert "QA passed" not in trunk_story.read_text(encoding="utf-8")
    assert git(workspace.artifacts, "status", "--porcelain").stdout.strip() == ""
    assert git(trees.artifacts, "status", "--porcelain").stdout.strip() == ""
