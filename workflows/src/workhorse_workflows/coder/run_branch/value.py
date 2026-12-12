"""The shapes a worktree snapshot."""
from __future__ import annotations

from workhorse_workflows.coder.role.result import CoderResult
from workhorse.pyflow import dry_run


class DirtyAtStart(CoderResult):
    """What was already dirty in the repo when this story started."""

    entries: list[str] = []
    notes: str = ""


class StoryCheckout(CoderResult):
    """`open_story` — the run's branch, the base its PRs target and the worktree it works in."""

    base_branch: str = ""
    story_branch: str = ""
    worktree: str = ""
    held: str = ""
    parked: str = ""


class StoryTips(CoderResult):
    """`record_tips` — the run branch's tip in each repository before the story builds, by folder."""

    tips: dict[str, str] = {}


class StorySquashed(CoderResult):
    """`squash_story` — the repositories whose story commits became one commit."""

    squashed: list[str] = []


class StoryCommitted(CoderResult):
    """`commit-story.py` — did the story's *work* land in any affected repo?"""

    committed: bool = False
    superseded_outcome: bool = False
    refused: str = ""


@dry_run(clean=True)
class WorktreeCleanliness(CoderResult):
    """`check_repos_clean` — has the agent left uncommitted work behind in any repo?"""

    clean: bool = False
    dirty: list[str] = []
    repos: list[str] = []


class StoryStamped(CoderResult):
    """`stamp_story_passed` — the story's `QA passed` status line, and whether it moved."""

    stamped: bool = False
    superseded_outcome: bool = False


__all__ = [
    "DirtyAtStart",
    "StoryCheckout",
    "StoryCommitted",
    "StorySquashed",
    "StoryTips",
    "StoryStamped",
    "WorktreeCleanliness",
]
