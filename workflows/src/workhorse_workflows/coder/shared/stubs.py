"""What the coder's gates return under `--dry-run`."""
from __future__ import annotations

from workhorse_workflows.coder.shared.schemas.queue import LaunchChecked, LaunchEntry, LaunchSet
from workhorse_workflows.coder.shared.schemas.settle import LockResult
from workhorse_workflows.coder.shared.schemas.story import StoryPaths

_SLUG = "dry-run-story"
_EPIC = "dry-run-epic"
_DIR = f"/dry-run/docs/epics/{_EPIC}/stories/{_SLUG}"


def story_paths(*_args: object, **_kwargs: object) -> StoryPaths:
    """`prepare_story` — a slug that resolved, so the per-story flows have work to do."""
    return StoryPaths(
        story_path=f"{_DIR}/story.md",
        spec_dir=f"{_DIR}/spec",
        qa_dir=f"{_DIR}/qa",
        story_slug=_SLUG,
        story_epic=_EPIC,
        story_id=_SLUG,
    )


def launch_set(*_args: object, **_kwargs: object) -> LaunchSet:
    """`resolve_launch` — one story to work, so the dry run walks the whole item path."""
    return LaunchSet(mode="epic", entries=[LaunchEntry(slug=_SLUG, id=_SLUG, epic=_EPIC)])


def launch_checked(*_args: object, **_kwargs: object) -> LaunchChecked:
    """`check_launch` — a run branch no book has to name."""
    return LaunchChecked(branch="run/dry-run")


def lock_held(*_args: object, **_kwargs: object) -> LockResult:
    """`take_lock` — the lock is free and this run holds it."""
    return LockResult(held=True)


__all__ = ["launch_checked", "launch_set", "lock_held", "story_paths"]

