"""The story spine's models — the three things every per-story flow resolves first."""
from __future__ import annotations

from workhorse_workflows.coder.shared.schemas._base import CoderResult


class StoryPaths(CoderResult):
    """`prepare-story.py` — a slug and an epic resolved to canonical absolute paths."""

    story_path: str = ""
    spec_dir: str = ""
    qa_dir: str = ""
    story_slug: str = ""
    story_epic: str = ""
    story_id: str = ""
    story_services: list[str] = []
    worktree: str = ""


class ActiveWorktree(CoderResult):
    """The active linked worktree QA bound to, or empty when QA stays on the launch folders."""

    worktree: str = ""
    branch: str = ""


class WorkspaceDirs(CoderResult):
    """`resolve-workspace-dirs.py` — every directory an agent turn in this run may read."""

    dirs: list[str] = []


class SpecsStamped(CoderResult):
    """`stamp-specs.py` — how many spec docs were given an OKF `type` this pass."""

    stamped: int = 0


class FixturesSynced(CoderResult):
    """Whether the story's `## Fixtures` was rewritten to the fixtures its `qa_plan.py` uses."""

    changed: bool = False


__all__ = ["ActiveWorktree", "FixturesSynced", "SpecsStamped", "StoryPaths", "WorkspaceDirs"]
