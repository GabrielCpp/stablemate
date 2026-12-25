"""Stacked branches: where a branch is cut from, how it follows a parent that merged, and how a branch only GitHub holds is adopted."""

from __future__ import annotations

import logging
import os
import subprocess
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from workhorse._vendor.stablemate_core import worktree
from workhorse._vendor.stablemate_core.proc import pid_alive
from workhorse.pyflow import WorkflowFailed
from workhorse.records import parse_run_record
from workhorse_workflows.coder.run_branch.record import (
    PLAY,
    REPLAYED_PREFIX,
    SETTLE,
    flag,
    read_record,
    record_cut,
    set_flag,
    update_record,
)
from workhorse_workflows.coder.work_item.story_folder import epics_dir
from workhorse_workflows.kit import (
    find_open_pr,
    origin_url,
    resolve_github_token,
    resolve_repo,
)
from workhorse_workflows.kit.worktrees import checkout_of, has_branch, main_folder

LIVE_SECONDS = 120
CHECKPOINT = "checkpoint.json"
RUN_RECORD = "run.json"

_git = worktree.git


def _succeeds(done: subprocess.CompletedProcess[str] | None) -> bool:
    return done is not None and done.returncode == 0


def _detail(done: subprocess.CompletedProcess[str] | None) -> str:
    return done.stderr.strip() if done is not None else "git could not run"


def rev(folder: Path, ref: str) -> str:
    """The commit *ref* names in *folder*, or nothing when it names none."""
    done = _git(folder, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return done.stdout.strip() if done is not None and done.returncode == 0 else ""


def ancestor(folder: Path, older: str, newer: str) -> bool:
    """Whether *older* is reachable from *newer*."""
    return _succeeds(_git(folder, "merge-base", "--is-ancestor", older, newer))


def _merge_base(folder: Path, first: str, second: str) -> str:
    done = _git(folder, "merge-base", first, second)
    return done.stdout.strip() if done is not None and done.returncode == 0 else ""


def fetch(folder: Path, branch: str) -> None:
    """Bring *branch* of origin into *folder*'s repository; a repository with no reachable origin is left as it is."""
    if origin_url(folder):
        _git(main_folder(folder), "fetch", "--quiet", "origin", branch)


def on_origin(folder: Path, branch: str) -> bool:
    """Whether origin holds *branch*, as of the last fetch."""
    return bool(rev(folder, f"refs/remotes/origin/{branch}"))


def on_origin_tip(folder: Path, branch: str) -> str:
    """The tip origin holds for *branch* after a fresh fetch, empty when it holds none."""
    fetch(folder, branch)
    return rev(folder, f"refs/remotes/origin/{branch}")


def open_pr_of(folder: Path, branch: str) -> Any:
    """The open pull request whose head is *branch* in *folder*'s repository, or None when there is none or GitHub cannot be read."""
    if not origin_url(folder):
        return None
    token = resolve_github_token(folder)
    if not token:
        return None
    gh_repo, _ = resolve_repo(folder, token)
    if gh_repo is None:
        return None
    return find_open_pr(gh_repo, branch)


def recorded_parent(folders: Iterable[Path], branch: str) -> str:
    """The parent any repository's record of *branch* names, or nothing when none names one."""
    for folder in folders:
        record = read_record(folder, branch) if has_branch(folder, branch) else None
        if record is not None and record.parent:
            return record.parent
    return ""


def cut_start(folder: Path, parent: str, trunk: str) -> str:
    """Where a new branch starts in *folder*: the head of the parent's open pull request, else trunk."""
    pr = open_pr_of(folder, parent)
    if pr is None:
        return trunk
    fetch(folder, parent)
    sha = str(pr.head.sha)
    if not rev(folder, sha):
        raise WorkflowFailed(f"the head {sha[:10]} of {parent}'s pull request is not in {folder.name} after a fetch")
    return sha


def adopt(folder: Path, branch: str, trunk: str, run_dir: str) -> bool:
    """Make a local branch of what origin holds under *branch* when there is no local one, and record its parent from its pull request."""
    main = main_folder(folder)
    if has_branch(main, branch) or not origin_url(main):
        return False
    fetch(main, branch)
    if not on_origin(main, branch):
        return False
    done = _git(main, "branch", branch, f"origin/{branch}")
    if not _succeeds(done):
        raise WorkflowFailed(f"cannot take {branch} from origin in {main.name}: {_detail(done)}")
    pr = open_pr_of(main, branch)
    base = str(pr.base.ref) if pr is not None else ""
    parent = "" if base == trunk else base
    if parent:
        fetch(main, parent)
    onto = f"origin/{parent}" if parent and on_origin(main, parent) else trunk
    fork = _merge_base(main, branch, onto) or rev(main, branch)
    record_cut(main, branch, parent, fork, run_dir)
    return True


def unmerged(tree: Path) -> list[str]:
    """The files a rebase in *tree* stopped on."""
    done = _git(tree, "diff", "--name-only", "--diff-filter=U")
    return done.stdout.split() if done is not None and done.returncode == 0 else []


def stage_resolved(tree: Path) -> None:
    """Stage each conflicted file of *tree* that no longer holds a conflict marker, so the operator's edit counts."""
    for name in unmerged(tree):
        try:
            text = (tree / name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if not any(line.startswith(MARKERS) for line in text.splitlines()):
            _git(tree, "add", "--", name)


def rebase_open(tree: Path) -> bool:
    """Whether a rebase is under way in *tree*."""
    for name in ("rebase-merge", "rebase-apply"):
        done = _git(tree, "rev-parse", "--git-path", name)
        if done is not None and done.returncode == 0 and (tree / done.stdout.strip()).is_dir():
            return True
    return False


REPLAYING = "replaying:"
REPLAYED = REPLAYED_PREFIX
OWED = "owed"
MARKERS = ("<<<<<<< ", ">>>>>>> ")


def _only_planning(folder: Path, before: str, onto: str) -> bool:
    """Whether *before* and *onto* differ in epics and stories alone, which no play reads."""
    main = main_folder(folder)
    done = _git(main, "diff", "--quiet", before, onto, "--", ".", f":(exclude,top){epics_dir(main)}")
    return _succeeds(done)


def _settle_record(folder: Path, branch: str, onto: str, parent: str | None) -> None:
    record = read_record(folder, branch)
    proven = record is not None and _only_planning(folder, record.fork, onto)
    fork = _merge_base(folder, branch, onto) or rev(folder, onto)
    update_record(folder, branch, fork=fork, parent=parent)
    set_flag(folder, branch, SETTLE, REPLAYED)
    if not proven:
        set_flag(folder, branch, PLAY, OWED)


def replay(folder: Path, branch: str, onto: str, fork: str, parent: str | None) -> list[str]:
    """Move the commits of *branch* past *fork* onto *onto* in the branch's checkout; the conflicting files when it stops, none when it is done."""
    tree = checkout_of(folder, branch)
    if tree is None:
        raise RuntimeError(f"no checkout holds {branch} in {folder.name}")
    set_flag(folder, branch, SETTLE, f"{REPLAYING}{rev(folder, onto)}")
    done = _git(tree, "rebase", "--onto", onto, fork)
    if _succeeds(done):
        _settle_record(folder, branch, onto, parent)
        return []
    files = unmerged(tree)
    if files:
        return files
    set_flag(folder, branch, SETTLE, "")
    raise RuntimeError(f"cannot replay {branch} onto {onto} in {folder.name}: {_detail(done)}")


def started_by_coder(folder: Path, branch: str) -> bool:
    """Whether the rebase open on *branch* is one a replay started, as opposed to one the operator began."""
    return flag(folder, branch, SETTLE).startswith(REPLAYING)


def resume(folder: Path, branch: str, onto: str, parent: str | None) -> list[str] | None:
    """Continue the rebase a replay left open in *branch*'s checkout. None when none is open, the conflicting files while they stay, else it is finished."""
    tree = checkout_of(folder, branch)
    if tree is None or not rebase_open(tree):
        return None
    held = flag(folder, branch, SETTLE)
    if held.startswith(REPLAYING):
        onto = held[len(REPLAYING) :] or onto
    files = unmerged(tree)
    if files:
        return files
    done = _git(tree, "-c", "core.editor=true", "rebase", "--continue")
    if not _succeeds(done):
        files = unmerged(tree)
        if files:
            return files
        raise RuntimeError(f"cannot continue the rebase of {branch} in {folder.name}: {_detail(done)}")
    _settle_record(folder, branch, onto, parent)
    return []


def relaunch(
    logger: logging.Logger,
    folder: Path,
    branch: str,
    alive: Callable[[str], bool],
    trunk: str,
) -> list[str]:
    """Keep an existing branch: continue a rebase left open, and once its parent is gone replay its own commits onto trunk. The conflicting files when that stops."""
    main = main_folder(folder)
    resumed = resume(main, branch, trunk, "")
    if resumed is not None:
        return resumed
    record = read_record(main, branch)
    if record is None or not record.parent or alive(record.parent):
        return []
    if ancestor(main, record.fork, trunk):
        update_record(main, branch, parent="")
        return []
    counted = _git(main, "rev-list", "--count", f"{record.fork}..{branch}")
    own = int(counted.stdout.strip() or "0") if counted is not None and counted.returncode == 0 else 0
    if own == 0:
        tree = checkout_of(main, branch)
        moved = _git(tree, "reset", "--keep", trunk) if tree is not None else _git(main, "branch", "-f", branch, trunk)
        if not _succeeds(moved):
            raise RuntimeError(f"cannot move {branch} onto {trunk} in {main.name}: {_detail(moved)}")
        update_record(main, branch, parent="", fork=rev(main, trunk))
        logger.info(
            "%s: %s holds no commit of its own, cut again from %s",
            main.name,
            branch,
            trunk,
        )
        return []
    logger.info(
        "%s: %s lost its parent %s, replaying its commits onto %s",
        main.name,
        branch,
        record.parent,
        trunk,
    )
    return replay(main, branch, trunk, record.fork, "")


def catch_up(logger: logging.Logger, folder: Path, branch: str, onto: str, parent: str | None) -> list[str]:
    """Replay *branch* onto *onto* when it is not already past it. The conflicting files when it stops."""
    main = main_folder(folder)
    record = read_record(main, branch)
    if record is None or ancestor(main, onto, branch):
        return []
    return replay(main, branch, onto, record.fork, parent)


def abort_rebase(folder: Path, branch: str) -> None:
    """Drop a rebase left open in *branch*'s checkout."""
    tree = checkout_of(folder, branch)
    if tree is not None and rebase_open(tree):
        _git(tree, "rebase", "--abort")
        set_flag(folder, branch, SETTLE, "")


def live(run_dir: Path) -> bool:
    """Whether another process is working the run in *run_dir*: its process runs and it stepped within two minutes."""
    try:
        age = time.time() - (run_dir / CHECKPOINT).stat().st_mtime
    except OSError:
        return False
    if age > LIVE_SECONDS:
        return False
    try:
        record = parse_run_record((run_dir / RUN_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    if record.terminal is not None or record.pid == os.getpid():
        return False
    return record.pid is None or pid_alive(record.pid)


__all__ = [
    "LIVE_SECONDS",
    "abort_rebase",
    "adopt",
    "ancestor",
    "catch_up",
    "cut_start",
    "fetch",
    "live",
    "on_origin",
    "on_origin_tip",
    "open_pr_of",
    "rebase_open",
    "recorded_parent",
    "relaunch",
    "replay",
    "resume",
    "stage_resolved",
    "started_by_coder",
    "rev",
    "unmerged",
]
