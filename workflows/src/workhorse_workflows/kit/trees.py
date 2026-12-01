"""A detached working tree of a repository at one commit, added and removed by path."""
from __future__ import annotations

import shutil
from pathlib import Path

from git.exc import GitError

from workhorse_workflows.kit.git import head_sha, open_repo


def remove_tree(repo: str | Path, dest: str | Path) -> None:
    """Remove the working tree at ``dest`` from ``repo``, leaving nothing behind when it is already gone."""
    target = Path(dest)
    if target.exists():
        try:
            open_repo(repo).git.worktree("remove", "--force", str(target))
        except GitError:
            shutil.rmtree(target, ignore_errors=True)
    open_repo(repo).git.worktree("prune")


def add_detached_tree(repo: str | Path, dest: str | Path, ref: str) -> str:
    """A working tree of ``repo`` at ``dest``, detached at ``ref``. One already there at that commit is kept. Returns the commit."""
    target = Path(dest)
    commit = head_sha(repo, f"{ref}^{{commit}}")
    if not commit:
        raise ValueError(f"{repo} has no commit {ref}")
    if target.exists() and head_sha(target) == commit:
        return commit
    remove_tree(repo, target)
    target.parent.mkdir(parents=True, exist_ok=True)
    open_repo(repo).git.worktree("add", "--detach", str(target), commit)
    return commit


__all__ = ["add_detached_tree", "remove_tree"]
