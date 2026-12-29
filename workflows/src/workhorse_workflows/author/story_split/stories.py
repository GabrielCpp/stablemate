"""The stories of one epic, read from the planning graph in coding order."""
from __future__ import annotations

import logging
from pathlib import Path

from ostler.select import is_done
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.author import blueprint
from workhorse_workflows.author.story_split.value import Stories, Story
from workhorse_workflows.kit.paths import ostler_for


@blueprint.node
def read_stories(logger: logging.Logger, epic: str, order: list[str], repo_dir: str = "") -> Stories:
    """Read the stories of an epic, those the turn named first and in its order."""
    found = ostler_for(repo_dir).reload().graph.epic_by_ref(epic)
    if found is None:
        raise WorkflowFailed(f"no epic '{epic}' on disk")
    listed = {ref: story for story in found.stories for ref in (story.eid, story.slug) if ref}
    named = [listed[ref] for ref in order if ref in listed]
    chosen = [*named, *(s for s in found.stories if all(s is not n for n in named))]
    logger.info("epic %s holds %d story(ies)", epic, len(chosen))
    return Stories(
        stories=[
            Story(id=s.eid or s.slug, title=s.title, path=str(s.story_md), lines=list(s.lines))
            for s in chosen
            if s.story_md is not None
        ]
    )


@blueprint.node
def done_story_snapshots(logger: logging.Logger, epic: str, repo_dir: str = "") -> dict[str, str]:
    """Snapshot the exact text of every DONE story under `epic` so amend cannot alter them."""
    found = ostler_for(repo_dir).reload().graph.epic_by_ref(epic)
    if found is None:
        return {}
    held = {
        str(s.story_md): s.story_md.read_text(encoding="utf-8")
        for s in found.stories
        if is_done(s.status) and s.story_md is not None and s.story_md.is_file()
    }
    logger.info("epic %s holds %d DONE story(ies) to preserve", epic, len(held))
    return held


@blueprint.node
def changed_done_stories(logger: logging.Logger, snapshots: dict[str, str]) -> list[str]:
    """List each DONE story path whose file was deleted or modified since `snapshots`."""
    touched = [
        raw_path
        for raw_path, expected in snapshots.items()
        if not Path(raw_path).is_file() or Path(raw_path).read_text(encoding="utf-8") != expected
    ]
    return touched


__all__ = ["changed_done_stories", "done_story_snapshots", "read_stories"]
