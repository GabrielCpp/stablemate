"""The run's worklist: the stories and follow-ups it works, and who may move each."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from workhorse import worklist as wl
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder.work_item import FOLLOW_UP

WORKLIST_FILE = "worklist.json"
ANSWER_LOG = "answers.md"

STORY = "story"
PROGRESS_KINDS = frozenset({STORY, FOLLOW_UP})

PENDING = "pending"
ACTIVE = "active"
DONE = "done"

SCHEME = wl.Scheme(
    done=frozenset({DONE}),
    active=frozenset({ACTIVE}),
    blocked=frozenset(),
)

FILERS: dict[str, frozenset[str]] = {
    STORY: frozenset({"launch", "amendment"}),
    FOLLOW_UP: frozenset({"dev", "ownership"}),
}

MOVERS: dict[str, frozenset[str]] = {
    STORY: frozenset({"standing"}),
    FOLLOW_UP: frozenset({"standing"}),
}


def worklist_path(run_dir: str | Path) -> Path:
    """Where the run keeps its worklist."""
    return Path(run_dir) / WORKLIST_FILE


def worklist(run_dir: str | Path) -> wl.WorkList:
    """The run's one worklist, under the coder's status scheme."""
    return wl.WorkList(wl.JsonBackend(worklist_path(run_dir)), SCHEME)


def _check(table: dict[str, frozenset[str]], kind: str, by: str, verb: str) -> None:
    allowed = table.get(kind, frozenset())
    if by not in allowed:
        raise WorkflowFailed(
            f"{by!r} may not {verb} {kind!r} items; only {sorted(allowed)} may"
        )


def file(work: wl.WorkList, items: Iterable[wl.WorkItem], *, by: str) -> list[wl.WorkItem]:
    """File new items, skipping any already filed with the same content."""
    stored = {it.id: it for it in work.items()}
    fresh: list[wl.WorkItem] = []
    for it in items:
        _check(FILERS, it.kind, by, "file")
        known = stored.get(it.id)
        if known is None:
            fresh.append(it)
            continue
        if known.digest != wl.payload_digest(it):
            raise WorkflowFailed(
                f"work item {it.id!r} was filed again with different content"
            )
    return work.add(fresh)


def move(
    work: wl.WorkList, ids: Iterable[str], status: str, *, kind: str, by: str
) -> int:
    """Set the status of the named items of one kind, on behalf of an allowed mover."""
    _check(MOVERS, kind, by, "move")
    return work.settle(ids, status, kind)


def story_items(entries: Sequence[dict[str, Any]], start: float = 0.0, stop: float | None = None) -> list[wl.WorkItem]:
    """Story items for ostler's story entries, spread over the order gap they are filed into."""
    step = 1.0 if stop is None else (stop - start) / (len(entries) + 1)
    return [
        wl.WorkItem(
            id=str(entry["slug"]),
            kind=STORY,
            status=PENDING,
            order=start + step * (i + 1),
            payload={
                "epic": str(entry.get("epic") or ""),
                "story_id": str(entry.get("id") or ""),
            },
        )
        for i, entry in enumerate(entries)
    ]


def amend(work: wl.WorkList, epic: str, entries: Sequence[dict[str, Any]]) -> list[wl.WorkItem]:
    """Re-file one epic's stories after a replan, keeping the ones already done."""
    progress = work.items(PROGRESS_KINDS)
    ours = [it for it in progress if it.payload.get("epic") == epic]
    for it in ours:
        if it.kind == STORY and it.status not in SCHEME.done:
            work.prune(it.id, STORY)
    kept = {it.id for it in work.items(STORY)}
    wanted = [entry for entry in entries if str(entry["slug"]) not in kept]
    first = min((it.order or 0 for it in ours), default=None)
    settled = [it.order or 0 for it in ours if it.status in SCHEME.done]
    before = [it.order or 0 for it in progress if it.payload.get("epic") != epic
              and first is not None and (it.order or 0) < first]
    start = max(settled, default=max(before, default=0.0))
    later = [it.order or 0 for it in progress if it.payload.get("epic") != epic
             and (it.order or 0) > start]
    stop = min(later, default=None)
    if stop is None:
        stop = max((it.order or 0 for it in progress), default=start) + len(wanted) + 1
    return file(work, story_items(wanted, start, stop), by="amendment")


def story_of(item: wl.WorkItem) -> str:
    """The story slug an item's work belongs to: its own id, or its parent's."""
    return str(item.payload.get("parent") or item.id)


def progress(work: wl.WorkList, current: str | None = None) -> wl.WorkSnapshot:
    """How far the run is through its stories and follow-ups."""
    return work.snapshot(current, PROGRESS_KINDS)


__all__ = [
    "ACTIVE",
    "ANSWER_LOG",
    "DONE",
    "FILERS",
    "FOLLOW_UP",
    "MOVERS",
    "PENDING",
    "PROGRESS_KINDS",
    "SCHEME",
    "STORY",
    "WORKLIST_FILE",
    "amend",
    "file",
    "move",
    "progress",
    "story_items",
    "story_of",
    "worklist",
    "worklist_path",
]
