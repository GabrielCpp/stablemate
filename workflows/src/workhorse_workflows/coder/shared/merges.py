"""A story branch merged into its epic branch, and the check that a story's dependencies already are."""
from __future__ import annotations

import logging
from pathlib import Path

from ostler import Ostler
from ostler.select import is_done
from workhorse._vendor.stablemate_core import config as core_config, worktree
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.branches import is_artifacts_repo
from workhorse_workflows.coder.shared.schemas.queue import StoryMerge
from workhorse_workflows.coder.shared.story import resolve_story
from workhorse_workflows.kit import find_docs_root, find_repo_root, resolve_workspace
from workhorse_workflows.kit.worktrees import BranchHeld, ensure_branch, ensure_worktree, has_branch, main_folder, remove_worktree


def _folders(repo_dir: str, workspace: str) -> list[Path]:
    """The main folder of every repository a story may have a branch in: the repo, its workspace members and the book."""
    members = [main_folder(Path(info["path"])) for info in resolve_workspace(workspace, repo_dir).values()]
    top = core_config.artifacts_toplevel()
    found = [main_folder(find_repo_root(repo_dir)), *members, *([top] if top is not None else [])]
    return list(dict.fromkeys(found))


def _is_ancestor(folder: Path, branch: str, into: str) -> bool:
    done = worktree.git(folder, "merge-base", "--is-ancestor", branch, into)
    return done is not None and done.returncode == 0


def epic_worktree(repo: Path, epic: str) -> Path:
    """The linked worktree of *repo* on the epic branch, created when absent."""
    return ensure_worktree(repo, epic)


def _conflicts(tree: Path) -> list[str]:
    done = worktree.git(tree, "diff", "--name-only", "--diff-filter=U")
    return sorted(done.stdout.split()) if done is not None else []


def _release_story_trees(logger: logging.Logger, branch: str, repo_dir: str, workspace: str) -> None:
    """Remove the story's worktree in each code repository once its branch is merged; the book's own is landed apart."""
    for folder in _folders(repo_dir, workspace):
        if not has_branch(folder, branch) or is_artifacts_repo(folder):
            continue
        try:
            removed = remove_worktree(folder, branch)
        except RuntimeError as exc:
            logger.warning("could not remove the worktree of %s in %s: %s", branch, folder.name, exc)
            continue
        if removed is not None:
            logger.info("%s: removed the worktree %s", folder.name, removed)


@blueprint.node
def merge_story(
    logger: logging.Logger, story: str = "", repo_dir: str = "", workspace: str = ""
) -> StoryMerge:
    """Merge the story branch into the epic branch, with a merge commit, in every repository the story changed."""
    facade = Ostler(find_docs_root(repo_dir))
    _, found = resolve_story(facade, story)
    branch = facade.branch(found.eid)
    epic = facade.branch(found.eid, epic=True)
    message = f"{found.title or found.slug}\n\nStory: {found.eid}"
    merged: list[str] = []
    conflicts: dict[str, list[str]] = {}
    held: list[str] = []
    for folder in _folders(repo_dir, workspace):
        if not has_branch(folder, branch):
            continue
        ensure_branch(folder, epic, "HEAD")
        if _is_ancestor(folder, branch, epic):
            continue
        try:
            tree = epic_worktree(folder, epic)
        except BranchHeld as exc:
            held.append(str(exc.checkout))
            continue
        done = worktree.git(tree, "merge", "--no-ff", "-m", message, branch)
        if done is not None and done.returncode == 0:
            logger.info("%s: %s merged into %s", folder.name, branch, epic)
            merged.append(folder.name)
            continue
        files = _conflicts(tree)
        worktree.git(tree, "merge", "--abort")
        if not files:
            detail = done.stderr.strip() if done is not None else "git could not run"
            raise WorkflowFailed(f"cannot merge {branch} into {epic} in {folder.name}: {detail}")
        conflicts[folder.name] = files
    if not conflicts and not held:
        _release_story_trees(logger, branch, repo_dir, workspace)
    return StoryMerge(merged=merged, conflicts=conflicts, held=held)


@blueprint.node
def check_dependencies(
    logger: logging.Logger, story: str = "", repo_dir: str = "", workspace: str = ""
) -> None:
    """Refuse a story whose dependency is not merged into its epic branch, before any branch is cut."""
    facade = Ostler(find_docs_root(repo_dir))
    _, found = resolve_story(facade, story)
    epic = facade.branch(found.eid, epic=True)
    folders = _folders(repo_dir, workspace)
    for dep in found.dependencies:
        located = facade.graph.find_story(dep) or facade.graph.story_by_slug(dep)
        if located is None:
            continue
        needed = located[1]
        needed_branch = facade.branch(needed.eid) if needed.eid else ""
        holders = [folder for folder in folders if needed_branch and has_branch(folder, needed_branch)]
        unmerged = (
            not is_done(needed.status)
            if not holders
            else any(not _is_ancestor(folder, needed_branch, epic) for folder in holders)
        )
        if unmerged:
            raise WorkflowFailed(f"story {found.eid} waits on {dep}, which is not merged into {epic}")
    logger.info("every dependency of %s is merged into %s", found.eid, epic)


__all__ = ["check_dependencies", "epic_worktree", "merge_story"]
