"""What the worktrees held before a turn."""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from git.exc import GitError
from workhorse._vendor.stablemate_core import books, config as core_config
from workhorse_workflows.kit import find_book_root, find_repo_root, resolve_workspace
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.run_branch.value import DirtyAtStart
from workhorse_workflows.kit import open_repo


def digest(root: Path, rel: str) -> str:
    """The sha256 of one worktree file, or `""` when it cannot be read."""
    try:
        return hashlib.sha256((root / rel).read_bytes()).hexdigest()
    except OSError:
        return ""


def untouched_since(root: Path, snapshot: tuple[str, ...]) -> set[str]:
    """Which snapshotted paths of *root* still hold exactly the bytes they held at story start."""
    held = str(root.resolve())
    untouched: set[str] = set()
    for entry in snapshot:
        rel, digested, rest = str(entry).partition("\0")
        recorded, _, owner = rest.partition("\0")
        if not rel or not digested or owner not in ("", held):
            continue
        if digest(root, rel) == recorded:
            untouched.add(rel)
    return untouched


def _dirty_entries(root: Path, owner: str = "") -> list[str]:
    """Each path of *root* that no commit holds as it stands, staged or not, with its digest, and *owner* when the entry names its checkout. A deleted path has an empty digest."""
    repo = open_repo(root)
    changed = [*repo.index.diff(None), *(repo.index.diff("HEAD") if repo.head.is_valid() else [])]
    dirty = [path for item in changed for path in (item.a_path, item.b_path) if path]
    dirty.extend(repo.untracked_files)
    suffix = f"\0{owner}" if owner else ""
    return [f"{rel}\0{digest(root, rel)}{suffix}" for rel in sorted(set(dirty))]


@blueprint.node
def snapshot_worktree_state(
    logger: logging.Logger,
    repo_dir: str = "",
    roots: list[str] | None = None,
    workspace: str = "",
) -> DirtyAtStart:
    """Record what was already dirty before this story's first dev turn, in the book root and each code repo of the run, or in each of *roots*."""
    if roots is None:
        book = Path(find_book_root(repo_dir)).resolve()
        members = [Path(repo["path"]).resolve() for repo in resolve_workspace(workspace, repo_dir).values()]
        checkouts = [(book, ""), *((member, str(member)) for member in dict.fromkeys(members) if member != book)]
    else:
        checkouts = [(resolved, str(resolved)) for resolved in (Path(r).resolve() for r in roots)]
    entries: list[str] = []
    for root, owner in checkouts:
        try:
            entries.extend(_dirty_entries(root, owner))
        except (GitError, OSError, TypeError, ValueError, RuntimeError) as exc:
            logger.info("could not read the worktree state at %s (%s) — nothing snapshotted there", root, exc)
            if not owner:
                return DirtyAtStart(entries=[], notes=f"worktree state unavailable: {exc}")
    logger.info(
        "snapshotted %d pre-existing dirty path(s) at %s",
        len(entries),
        ", ".join(str(root) for root, _ in checkouts),
    )
    return DirtyAtStart(
        entries=entries, notes=f"{len(entries)} path(s) were already dirty when the story started"
    )


def not_product_roots(repo_dir: str) -> list[Path]:
    """The resolved folders no proof is reopened by: the artifacts dir, and the book root of a workspace run."""
    artifacts = core_config.resolve_artifacts_dir().resolve()
    if books.book_in_repo(find_repo_root(repo_dir)):
        return [artifacts]
    return list(dict.fromkeys([artifacts, find_book_root(repo_dir).resolve()]))


def is_product(repo: Path, rel: str, excluded: list[Path]) -> bool:
    """Is *rel* of *repo* work a proof depends on: outside every *excluded* folder and not tool output?"""
    if story_folder.is_tool_output(rel):
        return False
    absolute = (repo / rel).resolve()
    return not any(absolute.is_relative_to(root) for root in excluded)


__all__ = [
    "digest",
    "is_product",
    "not_product_roots",
    "snapshot_worktree_state",
    "untouched_since",
]
