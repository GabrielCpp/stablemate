"""The reasons settle leaves a delivery as it is: a run on it, work GitHub lacks, a rebase the operator began."""
from __future__ import annotations

from pathlib import Path

from workhorse._vendor.stablemate_core import config as core_config, worktree
from workhorse.records import parse_run_record
from workhorse_workflows.coder.settle.deliveries import Delivery
from workhorse_workflows.coder.run_branch import base_branch
from workhorse_workflows.coder.run_branch.branch import book_worktree
from workhorse_workflows.coder.run_branch.record import REPLAYED_PREFIX, flag, SETTLE
from workhorse_workflows.kit.worktrees import checkout_of

BOOK = "the book"


def trees(item: Delivery) -> list[tuple[str, Path]]:
    """Every worktree of *item* that exists: `(repository name, folder)`, the book's last."""
    found = []
    for leg in item.legs:
        tree = checkout_of(leg.folder, item.branch)
        if tree is not None:
            found.append((leg.name, tree))
    book = book_worktree(item.branch)
    if book is not None:
        found.append((BOOK, book))
    return found


def dirty(tree: Path) -> bool:
    """Whether *tree* holds files its branch does not."""
    done = worktree.git(tree, "status", "--porcelain")
    return done is not None and bool(done.stdout.strip())


def settle_rebase(item: Delivery, name: str, tree: Path) -> bool:
    """Whether a rebase a replay of settle began is open in *tree*."""
    leg = item.leg(name)
    folder = core_config.artifacts_toplevel() if name == BOOK else (leg.folder if leg is not None else None)
    return folder is not None and base_branch.rebase_open(tree) and base_branch.started_by_coder(folder, item.branch)


def _stopped(run: Path) -> bool:
    try:
        return parse_run_record((run / base_branch.RUN_RECORD).read_text(encoding="utf-8")).terminal is None
    except (OSError, ValueError):
        return False


def run_hold(item: Delivery, own_runs: set[str]) -> str:
    """Why a run holds *item*: it is live on it, or it stopped and left uncommitted files."""
    for run in sorted(item.runs - own_runs):
        folder = Path(run)
        if base_branch.live(folder):
            return f"run {folder.name} is live on it"
        if _stopped(folder) and any(dirty(tree) for _, tree in trees(item)):
            return f"run {folder.name} left uncommitted files"
    return ""


def _lacks(item: Delivery, name: str) -> str:
    leg = item.leg(name)
    if leg is None or leg.pr.state == "none" or flag(leg.folder, item.branch, SETTLE).startswith(REPLAYED_PREFIX):
        return ""
    base_branch.fetch(leg.folder, item.branch)
    tip = base_branch.rev(leg.folder, item.branch)
    head = base_branch.rev(leg.folder, leg.pr.head)
    if not head or head == tip:
        return ""
    done = worktree.git(leg.folder, "rev-list", "--count", f"{head}..{tip}")
    return f"commits not on GitHub in {name}" if done is not None and done.stdout.strip() not in ("", "0") else ""


def work_hold(item: Delivery) -> str:
    """Why *item* has work GitHub does not: uncommitted files or a commit its pull request lacks."""
    for name, tree in trees(item):
        if settle_rebase(item, name, tree):
            continue
        if dirty(tree):
            return f"uncommitted files in {name}"
    for leg in item.legs:
        tree = checkout_of(leg.folder, item.branch)
        if tree is not None and settle_rebase(item, leg.name, tree):
            continue
        lacking = _lacks(item, leg.name)
        if lacking:
            return lacking
    return ""


def rebase_hold(item: Delivery) -> str:
    """Why *item* waits on a rebase the operator began."""
    for leg in item.legs:
        tree = checkout_of(leg.folder, item.branch)
        if tree is not None and base_branch.rebase_open(tree) and not base_branch.started_by_coder(leg.folder, item.branch):
            return f"rebase in progress in {leg.name}"
    return ""


__all__ = ["dirty", "rebase_hold", "run_hold", "settle_rebase", "trees", "work_hold"]
