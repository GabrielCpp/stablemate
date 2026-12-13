"""The stories of one epic, read from the planning graph in coding order."""
from __future__ import annotations

import logging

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


__all__ = ["read_stories"]
