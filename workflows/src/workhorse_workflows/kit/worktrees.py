"""Branches cut without a checkout, and the linked worktrees a run works in."""
from __future__ import annotations

from pathlib import Path

from platformdirs import user_data_dir
from workhorse._vendor.stablemate_core import config as core_config, worktree


class BranchHeld(Exception):
    """A checkout other than the run's own worktree has the branch checked out."""

    def __init__(self, checkout: Path, branch: str) -> None:
        super().__init__(f"{checkout} has {branch} checked out")
        self.checkout = checkout
        self.branch = branch


def worktree_root() -> Path:
    """The folder run worktrees are cut into: the configured one, else the user data folder."""
    return core_config.resolve_worktree_dir() or Path(user_data_dir("stablemate")) / "worktrees"


def main_folder(repo: Path) -> Path:
    """The main checkout of *repo*'s repository, whichever of its worktrees *repo* is."""
    return core_config.repository_identity(repo).main_folder


def worktree_path(repo: Path, branch: str) -> Path:
    """Where the worktree of *branch* in *repo*'s repository goes."""
    return worktree_root() / f"{main_folder(repo).name}-{branch.replace('/', '-')}"


def _git(repo: Path, *args: str) -> str:
    done = worktree.git(repo, *args)
    if done is None or done.returncode != 0:
        detail = done.stderr.strip() if done is not None else "git could not run"
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {detail}")
    return done.stdout


def has_branch(repo: Path, branch: str) -> bool:
    """Whether *repo* has a local branch named *branch*."""
    done = worktree.git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}")
    return done is not None and done.returncode == 0


def ensure_branch(repo: Path, branch: str, start: str) -> None:
    """Create *branch* at *start* when it is absent, and never touch a checkout."""
    if not has_branch(repo, branch):
        _git(main_folder(repo), "branch", branch, start)


def holder(repo: Path, branch: str) -> Path | None:
    """The checkout of *repo*'s repository that has *branch* checked out, if any."""
    main = main_folder(repo)
    found = core_config.checkout_on(main, branch)
    return None if found == main and _head(main) != branch else found


def _head(repo: Path) -> str:
    done = worktree.git(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    return done.stdout.strip() if done is not None and done.returncode == 0 else ""


def ensure_worktree(repo: Path, branch: str) -> Path:
    """The linked worktree of *repo* on *branch*, created when absent; a different checkout holding the branch raises `BranchHeld`."""
    target = worktree_path(repo, branch).resolve()
    held = holder(repo, branch)
    if held is not None:
        if held.resolve() == target:
            return target
        raise BranchHeld(held, branch)
    if target in _listed(repo):
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    _git(main_folder(repo), "worktree", "add", "--quiet", str(target), branch)
    return target


def prune_worktrees(repo: Path) -> None:
    """Forget every worktree listing of *repo*'s repository whose folder is gone."""
    worktree.git(main_folder(repo), "worktree", "prune")


def _listed(repo: Path) -> set[Path]:
    listed = _git(main_folder(repo), "worktree", "list", "--porcelain")
    return {Path(line[len("worktree ") :]).resolve() for line in listed.splitlines() if line.startswith("worktree ")}


def stray_folder(repo: Path, branch: str) -> Path | None:
    """The folder sitting where *branch*'s worktree goes that git does not list as a worktree, or None."""
    target = worktree_path(repo, branch).resolve()
    return target if target.exists() and target not in _listed(repo) else None


def checkout_of(repo: Path, branch: str) -> Path | None:
    """The checkout working *branch*: the one that has it checked out, else the run's own worktree of it when a rebase has left that one detached."""
    held = holder(repo, branch)
    if held is not None:
        return held
    target = worktree_path(repo, branch).resolve()
    return target if target in _listed(repo) else None


def remove_worktree(repo: Path, branch: str) -> Path | None:
    """Remove the linked worktree of *repo* on *branch*, and keep the branch; the main checkout is never removed."""
    main = main_folder(repo)
    held = holder(repo, branch)
    if held is None or held.resolve() == main.resolve():
        return None
    _git(main, "worktree", "remove", "--force", str(held))
    return held


__all__ = [
    "BranchHeld",
    "checkout_of",
    "ensure_branch",
    "ensure_worktree",
    "has_branch",
    "holder",
    "main_folder",
    "prune_worktrees",
    "stray_folder",
    "remove_worktree",
    "worktree_path",
    "worktree_root",
]
