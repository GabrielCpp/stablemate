"""The record a repository keeps of each branch the coder cut: its parent, the parent it had before that merged, the commit it was cut from and the run that cut it."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from workhorse._vendor.stablemate_core import worktree
from workhorse_workflows.kit.worktrees import main_folder

PARENT = "coder-parent"
FORK = "coder-fork"
RUN = "coder-run"
MERGED_PARENT = "coder-merged-parent"
SETTLE = "coder-settle"
CI = "coder-ci"
PLAY = "coder-play"
REPLAYED_PREFIX = "replayed"


@dataclass(frozen=True)
class Record:
    """What a repository's git config keeps of one coder-cut branch."""

    parent: str
    fork: str
    run: str
    merged_parent: str = ""


def _key(branch: str, name: str) -> str:
    return f"branch.{branch}.{name}"


def _get(repo: Path, branch: str, name: str) -> str | None:
    done = worktree.git(repo, "config", "--get", _key(branch, name))
    if done is None or done.returncode != 0:
        return None
    return done.stdout.rstrip("\n")


def _set(repo: Path, branch: str, name: str, value: str) -> None:
    done = worktree.git(repo, "config", _key(branch, name), value)
    if done is None or done.returncode != 0:
        detail = done.stderr.strip() if done is not None else "git could not run"
        raise RuntimeError(f"cannot record {name} of {branch} in {repo}: {detail}")


def record_cut(repo: Path, branch: str, parent: str, fork: str, run: str) -> None:
    """Write the record of *branch* into *repo*'s repository."""
    main = main_folder(repo)
    _set(main, branch, PARENT, parent)
    _set(main, branch, FORK, fork)
    _set(main, branch, RUN, run)


def update_record(repo: Path, branch: str, *, parent: str | None = None, fork: str | None = None) -> None:
    """Change the parent or the fork of *branch*'s record, leaving the rest as it was."""
    main = main_folder(repo)
    if parent is not None:
        old = _get(main, branch, PARENT)
        if parent == "" and old:
            _set(main, branch, MERGED_PARENT, old)
        _set(main, branch, PARENT, parent)
    if fork is not None:
        _set(main, branch, FORK, fork)


def read_record(repo: Path, branch: str) -> Record | None:
    """The record of *branch* in *repo*'s repository, or None when the coder never cut it there."""
    main = main_folder(repo)
    parent, fork, run = (_get(main, branch, name) for name in (PARENT, FORK, RUN))
    if parent is None or fork is None or run is None:
        return None
    return Record(parent=parent, fork=fork, run=run, merged_parent=_get(main, branch, MERGED_PARENT) or "")


def clear_record(repo: Path, branch: str) -> None:
    """Drop the record of *branch*; deleting the branch drops it too."""
    main = main_folder(repo)
    for name in (PARENT, FORK, RUN, MERGED_PARENT, SETTLE, CI, PLAY):
        worktree.git(main, "config", "--unset", _key(branch, name))


def recorded_branches(repo: Path) -> list[str]:
    """The branches *repo*'s repository holds a record of."""
    done = worktree.git(main_folder(repo), "config", "--get-regexp", rf"^branch\..*\.{RUN}$")
    if done is None or done.returncode != 0:
        return []
    prefix, suffix = "branch.", f".{RUN}"
    return sorted(line.split(" ", 1)[0][len(prefix) : -len(suffix)] for line in done.stdout.splitlines() if line)


def flag(repo: Path, branch: str, name: str) -> str:
    """The value of the settle flag *name* on *branch*, empty when unset."""
    return _get(main_folder(repo), branch, name) or ""


def set_flag(repo: Path, branch: str, name: str, value: str) -> None:
    """Set the settle flag *name* on *branch*; an empty value drops it."""
    main = main_folder(repo)
    if value:
        _set(main, branch, name, value)
    else:
        worktree.git(main, "config", "--unset", _key(branch, name))


__all__ = [
    "CI",
    "MERGED_PARENT",
    "REPLAYED_PREFIX",
    "RUN",
    "SETTLE",
    "Record",
    "clear_record",
    "flag",
    "read_record",
    "record_cut",
    "recorded_branches",
    "set_flag",
    "update_record",
]
