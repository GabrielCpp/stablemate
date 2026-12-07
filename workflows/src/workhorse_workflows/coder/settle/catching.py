"""Catching one open leg of a delivery up on its base: the replay, the lease push and the conflict it may stop on."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from workhorse._vendor.stablemate_core import worktree
from workhorse_workflows.coder.settle import remote
from workhorse_workflows.coder.settle.deliveries import Delivery, Leg
from workhorse_workflows.coder.shared import stacking
from workhorse_workflows.coder.shared.branches import resolve_trunk
from workhorse_workflows.coder.shared.delivery import CI, REPLAYED_PREFIX, SETTLE, flag, set_flag, update_record
from workhorse_workflows.kit.worktrees import BranchHeld, checkout_of, ensure_worktree

MARKERS = ("<<<<<<< ", ">>>>>>> ")


@dataclass
class Caught:
    """What catching one leg up came to: `still`, `caught`, `conflict`, `moved` or `held`."""

    kind: str
    label: str = ""
    reason: str = ""
    files: list[str] = field(default_factory=list)
    tree: Path | None = None
    onto: str = ""
    follow_ci: bool = False


def stage_resolved(tree: Path) -> None:
    """Stage each conflicted file of *tree* that no longer holds a conflict marker, so the operator's edit counts."""
    for name in stacking.unmerged(tree):
        try:
            text = (tree / name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if not any(line.startswith(MARKERS) for line in text.splitlines()):
            worktree.git(tree, "add", "--", name)


def base_of(item: Delivery, leg: Leg, parent: Delivery | None) -> tuple[str, str]:
    """The branch this leg is built on and the ref its tip is: the parent while the parent's pull request is open here, else trunk."""
    held = parent.leg(leg.name) if parent is not None else None
    named = leg.record.parent if leg.record else ""
    if named and held is not None and held.pr.state == "open":
        return named, stacking.rev(leg.folder, named) or stacking.rev(leg.folder, f"origin/{named}")
    trunk = resolve_trunk(leg.folder)
    stacking.fetch(leg.folder, trunk)
    fresh = f"origin/{trunk}"
    return trunk, fresh if stacking.rev(leg.folder, fresh) else trunk


def catch_up(logger: logging.Logger, item: Delivery, leg: Leg, parent: Delivery | None) -> Caught:
    """Bring *leg*'s branch up on its base and push it with a lease on the head GitHub showed."""
    folder, branch = leg.folder, item.branch
    tree = checkout_of(folder, branch)
    if tree is not None and stacking.rebase_open(tree) and stacking.started_by_coder(folder, branch):
        stage_resolved(tree)
        files = stacking.resume(folder, branch, resolve_trunk(folder), None)
        if files:
            return Caught("conflict", files=files, tree=tree, onto=flag(folder, branch, SETTLE).partition(":")[2])
        return _push(item, leg, leg.record.parent if leg.record else "")
    if leg.record is None:
        return Caught("still")
    base, onto = base_of(item, leg, parent)
    trunk = resolve_trunk(folder)
    if leg.pr.base != base and not remote.edit_pr(folder, branch, base=base):
        return Caught("held", reason=f"could not point {branch} at {base} in {leg.name}")
    wanted = "" if base == trunk else base
    if leg.record.parent != wanted:
        update_record(folder, branch, parent=wanted)
    replayed = flag(folder, branch, SETTLE).startswith(REPLAYED_PREFIX)
    tip = stacking.rev(folder, branch)
    if not replayed and leg.pr.head:
        head = stacking.rev(folder, leg.pr.head)
        if head and not stacking.ancestor(folder, head, tip):
            return Caught("moved")
    if not stacking.ancestor(folder, onto, branch):
        try:
            tree = tree or ensure_worktree(folder, branch)
        except BranchHeld as held:
            return Caught("held", reason=f"{held.checkout} has {branch} checked out")
        files = stacking.replay(folder, branch, onto, leg.record.fork, None)
        if files:
            return Caught("conflict", files=files, tree=tree, onto=onto)
    return _push(item, leg, base)


def _push(item: Delivery, leg: Leg, base: str) -> Caught:
    folder, branch = leg.folder, item.branch
    label = base or resolve_trunk(folder)
    held = flag(folder, branch, SETTLE)
    if held.startswith(REPLAYED_PREFIX):
        if held == REPLAYED_PREFIX:
            set_flag(folder, branch, SETTLE, f"{REPLAYED_PREFIX}:{leg.pr.head}")
            held = f"{REPLAYED_PREFIX}:{leg.pr.head}"
        if not remote.push(folder, branch, held.partition(":")[2]):
            return Caught("moved")
        set_flag(folder, branch, SETTLE, "")
        set_flag(folder, branch, CI, "pending")
        return Caught("caught", label=label, follow_ci=True)
    if flag(folder, branch, CI) == "pending":
        return Caught("caught", label=label, follow_ci=True)
    return Caught("still")


__all__ = ["Caught", "base_of", "catch_up", "stage_resolved"]
