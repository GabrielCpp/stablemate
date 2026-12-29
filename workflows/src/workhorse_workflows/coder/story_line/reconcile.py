"""Live milestone amendment reconciliation: sync artifacts trunk, replay book worktree, and refresh the worklist."""
from __future__ import annotations

import logging
from pathlib import Path

from pydantic import Field
from workhorse import worklist as wl
from workhorse._vendor.stablemate_core import config as core_config, worktree
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.launch.story import resolve_launch
from workhorse_workflows.coder.launch.value import LaunchEntry
from workhorse_workflows.coder.role.result import CoderResult
from workhorse_workflows.coder.run_branch import base_branch
from workhorse_workflows.coder.run_branch.branch import book_worktree, resolve_trunk, trunk_tip
from workhorse_workflows.coder.run_branch.record import read_record
from workhorse_workflows.coder.work_item import work as listing
from workhorse_workflows.kit import current_branch, origin_url

PAUSE_HANDLED_FILE = "pause-handled.txt"
AMEND_GATE_FILE = "amend-gate.md"
_FALSY_TOKENS = frozenset({"", "0", "false", "no", "off"})


class Reconciled(CoderResult):
    """`reconcile_amendment`: newly queued stories and already-done refs after an amendment sync."""

    entries: list[LaunchEntry] = Field(default_factory=list)
    done_refs: list[str] = Field(default_factory=list)
    dropped: list[str] = Field(default_factory=list)
    enqueued: list[str] = Field(default_factory=list)


def pause_token(pause: str | bool) -> str:
    """Normalize *pause* into a handled-marker token, or empty string when not paused."""
    if pause is False:
        return ""
    if pause is True:
        return "true"
    cleaned = str(pause).strip()
    return "" if cleaned.lower() in _FALSY_TOKENS else cleaned


def should_pause(run_dir: Path, pause: str | bool) -> bool:
    """Whether *pause* requests a new Amend Gate pause that has not already been handled."""
    token = pause_token(pause)
    if not token:
        return False
    marker = run_dir / PAUSE_HANDLED_FILE
    if marker.is_file():
        try:
            if marker.read_text(encoding="utf-8").strip() == token:
                return False
        except OSError:
            pass
    return True


def record_pause_handled(run_dir: Path, pause: str | bool) -> None:
    """Record *pause* as handled in *run_dir* so returning to `pick` never loops on the same pause."""
    token = pause_token(pause)
    if not token:
        return
    marker = run_dir / PAUSE_HANDLED_FILE
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(f"{token}\n", encoding="utf-8")


def amend_gate_text(milestone: str, branch: str) -> str:
    """The prompt shown on the Amend Gate when a run pauses at a story boundary."""
    target = milestone or branch or "this run"
    return (
        f"Paused at a story boundary for `{target}`.\n\n"
        "Amend the milestone pages and run `workhorse-author --amend` (and push artifacts trunk if remote). "
        "Reply to this gate when ready to reconcile the book branch and worklist and resume picking."
    )


def _sync_artifacts_and_book(logger: logging.Logger, branch: str) -> None:
    """Fast-forward artifacts trunk from origin when reachable, then replay the run's book worktree onto it."""
    top = core_config.artifacts_toplevel()
    if top is None:
        return
    trunk = resolve_trunk(top)
    if origin_url(top):
        base_branch.fetch(top, trunk)
        remote_tip = base_branch.rev(top, f"origin/{trunk}")
        if remote_tip and not base_branch.ancestor(top, remote_tip, trunk):
            if current_branch(top) == trunk:
                done = worktree.git(top, "merge", "--ff-only", f"origin/{trunk}")
            else:
                if not base_branch.ancestor(top, trunk, remote_tip):
                    raise WorkflowFailed(
                        f"reconcile: cannot fast-forward {top.name} {trunk} onto origin/{trunk}: local branch has diverged"
                    )
                done = worktree.git(top, "branch", "-f", trunk, f"origin/{trunk}")
            if done is None or done.returncode != 0:
                detail = done.stderr.strip() if done is not None else "git could not run"
                raise WorkflowFailed(f"reconcile: cannot fast-forward {top.name} {trunk} onto origin/{trunk}: {detail}")
            logger.info("fast-forwarded %s %s to origin/%s", top.name, trunk, trunk)

    if not branch:
        return
    tree = book_worktree(branch)
    if tree is None:
        return
    onto = trunk_tip(top)
    if base_branch.ancestor(top, onto, branch):
        return
    if read_record(top, branch) is not None:
        files = base_branch.catch_up(logger, top, branch, onto, None)
        if files:
            raise WorkflowFailed(f"reconcile: book branch {branch} conflicts with {onto}: {', '.join(files)}")
        logger.info("replayed book branch %s onto %s", branch, onto)
        return
    done = worktree.git(tree, "rebase", onto)
    if done is None or done.returncode != 0:
        files = base_branch.unmerged(tree)
        worktree.git(tree, "rebase", "--abort")
        detail = ", ".join(files) if files else (done.stderr.strip() if done is not None else "git could not run")
        raise WorkflowFailed(f"reconcile: cannot rebase book branch {branch} onto {onto}: {detail}")
    logger.info("rebased book branch %s onto %s", branch, onto)


def _reconcile_worklist(
    run_dir: Path,
    entries: list[LaunchEntry],
) -> tuple[list[LaunchEntry], list[str], list[str], list[str]]:
    """Keep DONE stories, drop obsolete PENDING stories, and enqueue new/revised stories in order."""
    board = listing.worklist(run_dir)
    stored = board.items()
    other = [it for it in stored if it.kind != listing.STORY]
    stories = [it for it in stored if it.kind == listing.STORY]
    done_items = [it for it in stories if it.status == listing.DONE]
    done_ids = {it.id for it in done_items}
    done_refs = [
        ref
        for it in done_items
        for ref in (it.id, str(it.payload.get("story_id") or ""))
        if ref
    ]
    prev_open = [it.id for it in stories if it.status != listing.DONE]
    remaining = [entry for entry in entries if entry.slug not in done_ids]
    next_slugs = {entry.slug for entry in remaining}
    dropped = [slug for slug in prev_open if slug not in next_slugs]

    start_order = max((float(it.order or 0.0) for it in done_items), default=0.0)
    new_pending = listing.story_items([entry.model_dump() for entry in remaining], start=start_order)
    for item in new_pending:
        item.digest = wl.payload_digest(item)
    board.backend.save([*other, *done_items, *new_pending])
    return remaining, done_refs, dropped, [entry.slug for entry in remaining]


@blueprint.node
def reconcile_amendment(
    logger: logging.Logger,
    run_dir: str,
    milestone: str = "",
    epic: str = "",
    story: str = "",
    branch: str = "",
    pause: str | bool = False,
    repo_dir: str = "",
) -> Reconciled:
    """Sync artifacts trunk and book branch, refresh the worklist preserving DONE stories, and clear the pause marker."""
    _sync_artifacts_and_book(logger, branch)
    launch = resolve_launch(logger, milestone, epic, story, repo_dir=repo_dir)
    run_path = Path(run_dir)
    remaining, done_refs, dropped, enqueued = _reconcile_worklist(run_path, launch.entries)
    record_pause_handled(run_path, pause)
    logger.info(
        "reconciled amendment: preserved %d done ref(s), dropped %d pending, enqueued %d story(ies)",
        len(done_refs),
        len(dropped),
        len(enqueued),
    )
    return Reconciled(entries=remaining, done_refs=done_refs, dropped=dropped, enqueued=enqueued)


__all__ = [
    "AMEND_GATE_FILE",
    "PAUSE_HANDLED_FILE",
    "Reconciled",
    "amend_gate_text",
    "pause_token",
    "reconcile_amendment",
    "record_pause_handled",
    "should_pause",
]
