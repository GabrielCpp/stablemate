"""The check that a story's dependencies are already where the run builds from."""
from __future__ import annotations

import logging
from pathlib import Path

from ostler import Ostler
from ostler.select import is_done
from workhorse._vendor.stablemate_core import worktree
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.branches import repo_folders, resolve_trunk, stack_start_ref
from workhorse_workflows.coder.shared.story import resolve_story
from workhorse_workflows.kit import find_docs_root
from workhorse_workflows.kit.worktrees import has_branch


def _is_ancestor(folder: Path, branch: str, into: str) -> bool:
    done = worktree.git(folder, "merge-base", "--is-ancestor", branch, into)
    return done is not None and done.returncode == 0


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
    facade = Ostler(find_docs_root(repo_dir))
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
        needed_branch = facade.branch(needed.eid) if needed.eid else ""
        holders = [folder for folder in folders if needed_branch and has_branch(folder, needed_branch)]
        landed = bool(holders) and all(
            _is_ancestor(folder, needed_branch, resolve_trunk(folder))
            or (
                bool(requested)
                and (ref := stack_start_ref(folder, requested)) is not None
                and _is_ancestor(folder, needed_branch, ref)
            )
            for folder in holders
        )
        if not landed:
            where = f"trunk or {requested}" if requested else "trunk"
            raise WorkflowFailed(f"story {found.eid} waits on {dep}, which is not in {where} or earlier in the run")
    logger.info("every dependency of %s is in place", found.eid)


__all__ = ["check_dependencies"]
