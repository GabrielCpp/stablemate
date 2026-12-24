"""Committing a story's leftovers and checking that its repositories are clean."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from _epics import epics_root
from _workspace import Workspace, cut_run_worktrees
from workhorse_workflows.coder.run_branch import story_commit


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


def test_the_leftovers_commit_lands_exactly_the_dirty_paths(
    repo: Path,
    logger: logging.Logger,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    spec = _book(repo, write, git, monkeypatch, tmp_path)
    write(repo / "src" / "server.py", "def run():\n    return 2\n")
    write(repo / "src" / "mine.py", "# not the run's\n")

    result = story_commit.commit_leftovers(
        logger,
        epic=EPIC,
        story_slug=SLUG,
        spec_dir=spec,
        dirty=[f"{repo.name}:src/server.py"],
        repo_dir=str(repo),
    )

    assert result.committed
    assert git(repo, "show", "--name-only", "--format=%s", "HEAD").stdout.split() [-1] == "src/server.py"
    assert git(repo, "status", "--porcelain").stdout.strip() == "?? src/mine.py"


def test_the_leftovers_commit_has_nothing_to_land_when_nothing_is_dirty(
    repo: Path,
    logger: logging.Logger,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    spec = _book(repo, write, git, monkeypatch, tmp_path)

    result = story_commit.commit_leftovers(
        logger, epic=EPIC, story_slug=SLUG, spec_dir=spec, dirty=[], repo_dir=str(repo)
    )

    assert not result.committed


def test_the_clean_check_skips_the_artifacts_dir_only_when_asked(
    repo: Path,
    logger: logging.Logger,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    spec = _book(repo, write, git, monkeypatch, tmp_path)
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(repo / "artifacts"))
    write(repo / "artifacts" / "backlogs" / "qa" / "record.json", "{}\n")
    write(repo / "src" / "extra.py", "X = 1\n")

    kept = story_commit.check_repos_clean(
        logger, story_slug=SLUG, spec_dir=spec, repo_dir=str(repo), skip_artifacts=True
    )
    counted = story_commit.check_repos_clean(
        logger, story_slug=SLUG, spec_dir=spec, repo_dir=str(repo)
    )

    assert kept.dirty == [f"{repo.name}:src/extra.py"], kept
    assert sorted(counted.dirty) == [
        f"{repo.name}:artifacts/backlogs/qa/record.json",
        f"{repo.name}:src/extra.py",
    ], counted


STORY_FILE = """---
id: STORY-1
type: story
services: [api]
---

# Story One

## Implementation Status

- **Status**: Done
"""


def test_stamp_story_passed_in_mode_b_marks_the_story_in_the_docs_root(
    workspace: Workspace,
    tmp_path: Path,
    logger: logging.Logger,
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
) -> None:
    story = write(epics_root() / EPIC / "stories" / SLUG / "story.md", STORY_FILE)
    write(epics_root() / EPIC / "epic.md", f"---\ntitle: Epic One\nstatus: active\n---\n\n# Epic One\n\n## Stories\n\n### {SLUG}\n\n- title: Story One\n")
    trees = cut_run_worktrees(workspace, tmp_path / "trees", "run/coder-t", git)

    result = story_commit.stamp_story_passed(
        logger, epic=EPIC, story_slug=SLUG, story_id=SLUG, repo_dir=str(trees.artifacts)
    )

    assert result.stamped
    assert "QA passed" in story.read_text()

    taken_back = story_commit.unstamp_story(
        logger, epic=EPIC, story_slug=SLUG, story_id=SLUG, repo_dir=str(trees.artifacts)
    )

    assert taken_back.stamped
    assert "QA passed" not in story.read_text()
