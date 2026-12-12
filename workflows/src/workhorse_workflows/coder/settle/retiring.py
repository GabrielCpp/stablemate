"""Clearing away a delivery that no pull request of is open: its book, its children's bases, its worktrees and branches."""
from __future__ import annotations

import logging
from pathlib import Path

from workhorse._vendor.stablemate_core import book_branch, config as core_config, worktree
from workhorse_workflows.coder.settle import catching, remote
from workhorse_workflows.coder.settle.deliveries import Delivery
from workhorse_workflows.coder.run_branch import base_branch
from workhorse_workflows.coder.run_branch.branch import resolve_trunk
from workhorse_workflows.coder.run_branch.record import clear_record, read_record, update_record
from workhorse_workflows.coder.shared.schemas.settle import Conflict
from workhorse_workflows.kit import origin_url
from workhorse_workflows.kit.worktrees import BranchHeld, checkout_of, ensure_worktree, has_branch, holder, main_folder, remove_worktree


def checked_out(item: Delivery) -> str:
    """The repository whose own checkout has *item*'s branch checked out, which no worktree removal can free."""
    for leg in item.legs:
        held = holder(leg.folder, item.branch)
        if held is not None and held.resolve() == main_folder(leg.folder).resolve():
            return leg.name
    return ""


def point_children(item: Delivery, everyone: list[Delivery]) -> str:
    """Point each child of *item* at where *item* merged before its branch goes; why one could not be, else nothing."""
    for child in everyone:
        if child is item:
            continue
        for leg in child.legs:
            if leg.record is None or leg.record.parent != item.branch:
                continue
            mine = item.leg(leg.name)
            trunk = resolve_trunk(leg.folder)
            base = mine.pr.base if mine is not None and mine.pr.state == "merged" else trunk
            if leg.pr.state == "open" and not remote.edit_pr(leg.folder, child.branch, base=base):
                return f"could not point {child.branch} at {base} in {leg.name}"
            update_record(leg.folder, child.branch, parent="" if base == trunk else base)
    return ""


def _base_of(top: Path) -> str:
    done = worktree.git(top, "symbolic-ref", "--quiet", "--short", "HEAD")
    return done.stdout.strip() if done is not None and done.returncode == 0 else ""


def push_artifacts(top: Path, base: str) -> str:
    """Push the artifacts trunk when origin lacks what it holds; why that failed, else nothing."""
    if not base or not origin_url(top):
        return ""
    base_branch.fetch(top, base)
    tip = base_branch.rev(top, base)
    known = base_branch.rev(top, f"origin/{base}")
    if known and (known == tip or base_branch.ancestor(top, tip, known)):
        return ""
    return "" if remote.push(top, base) else "the book could not be pushed to origin"


def land_book(logger: logging.Logger, item: Delivery) -> tuple[str, list[Conflict]]:
    """Land *item*'s book on the artifacts trunk and push it; a failure reason, or the conflicts of replaying it first."""
    top = core_config.artifacts_toplevel()
    if top is None:
        return "", []
    base = _base_of(top)
    if has_branch(top, item.branch):
        try:
            ensure_worktree(top, item.branch)
        except BranchHeld as held:
            return f"{held.checkout} holds the book branch", []
        if base and read_record(top, item.branch) is not None:
            tree = checkout_of(top, item.branch)
            try:
                if tree is not None and base_branch.rebase_open(tree) and base_branch.started_by_coder(top, item.branch):
                    catching.stage_resolved(tree)
                    files = base_branch.resume(top, item.branch, base, None) or []
                else:
                    files = base_branch.catch_up(logger, top, item.branch, base, None)
            except RuntimeError as exc:
                return str(exc), []
            if files:
                tree = checkout_of(top, item.branch)
                return "", [Conflict(branch=item.branch, repo=top.name, tree=str(tree), files=files, onto=base)]
        try:
            landing, _ = book_branch.close_book_branch(item.branch)
        except core_config.ConfigError as exc:
            return str(exc), []
        logger.info("book %s %s: %s", landing.action, item.branch, landing.reason)
        if landing.action in ("kept", "conflict"):
            return f"the book was not landed: {landing.reason}", []
    clear_record(top, item.branch)
    return push_artifacts(top, base), []


def fold_book(logger: logging.Logger, item: Delivery, parent: str) -> str:
    """Fold *item*'s book into *parent*'s book branch; why it could not be, else nothing."""
    top = core_config.artifacts_toplevel()
    if top is None or not has_branch(top, item.branch):
        return ""
    try:
        into = ensure_worktree(top, parent)
        child = checkout_of(top, item.branch) or ensure_worktree(top, item.branch)
    except BranchHeld as held:
        return f"{held.checkout} holds a book branch"
    landing = book_branch.land(into, child, item.branch, parent)
    logger.info("book %s %s into %s: %s", landing.action, item.branch, parent, landing.reason)
    if landing.action in ("kept", "conflict"):
        return f"the book was not folded into {parent}: {landing.reason}"
    worktree.retire(path=child, branch=item.branch, base=parent, repo_dir=top)
    clear_record(top, item.branch)
    return ""


def remove_worktrees(item: Delivery) -> None:
    """Remove every worktree of *item*, the book's too, and keep its branches."""
    for leg in item.legs:
        remove_worktree(leg.folder, item.branch)
    top = core_config.artifacts_toplevel()
    if top is not None and has_branch(top, item.branch):
        remove_worktree(top, item.branch)


def remove_branches(item: Delivery) -> None:
    """Delete *item*'s local branches and records in every code repository."""
    for leg in item.legs:
        worktree.git(main_folder(leg.folder), "branch", "-D", item.branch)
        clear_record(leg.folder, item.branch)


__all__ = ["checked_out", "fold_book", "land_book", "point_children", "push_artifacts", "remove_branches", "remove_worktrees"]
