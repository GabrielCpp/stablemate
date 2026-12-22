"""The check that a story's dependencies are already where the run builds from."""
from __future__ import annotations

import logging
from pathlib import Path

from ostler import Ostler
from ostler.model import Epic, Story
from ostler.select import is_done
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.run_branch.branch import repo_folders, resolve_trunk, stack_start_ref
from workhorse_workflows.coder.run_branch.base_branch import ancestor
from workhorse_workflows.coder.work_item.story import resolve_story
from workhorse_workflows.kit.paths import ostler_for
from workhorse_workflows.kit.worktrees import has_branch


def _branches(facade: Ostler, epic: Epic, story: Story) -> list[str]:
    """Every branch a run may have built *story* on: its own, its epic's and its milestones'."""
    refs = [story.eid, epic.eid, *(m.eid for m in facade.graph.milestones if epic.name in m.epics)]
    return [facade.branch(ref) for ref in refs if ref]


def _in_place(folders: list[Path], branch: str, requested: str) -> bool:
    """Whether every repository that holds *branch* has it in its trunk or in the *requested* base."""
    holders = [folder for folder in folders if has_branch(folder, branch)]
    return bool(holders) and all(
        ancestor(folder, branch, resolve_trunk(folder))
        or (
            bool(requested)
            and (ref := stack_start_ref(folder, requested)) is not None
            and ancestor(folder, branch, ref)
        )
        for folder in holders
    )


@blueprint.node
def check_dependencies(
    logger: logging.Logger,
    story: str = "",
    repo_dir: str = "",
    workspace: str = "",
    base_branch: str = "",
    earlier: list[str] | None = None,
) -> None:
    """Refuse a story whose dependency is in neither trunk, the base branch nor earlier in the run, before any branch is cut."""
    facade = ostler_for(repo_dir)
    _, found = resolve_story(facade, story)
    folders = repo_folders(repo_dir, workspace)
    requested = base_branch.strip()
    ahead = set(earlier or [])
    for dep in found.dependencies:
        located = facade.graph.find_story(dep) or facade.graph.story_by_slug(dep)
        if located is None:
            continue
        needed = located[1]
        if is_done(needed.status) or {dep, needed.eid, needed.slug} & ahead:
            continue
        if not any(_in_place(folders, branch, requested) for branch in _branches(facade, located[0], needed)):
            where = f"trunk or {requested}" if requested else "trunk"
            raise WorkflowFailed(f"story {found.eid} waits on {dep}, which is not in {where} or earlier in the run")
    logger.info("every dependency of %s is in place", found.eid)


__all__ = ["check_dependencies"]
