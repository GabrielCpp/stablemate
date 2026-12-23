"""The dispatch items table: each queued item's status, pid and exit."""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from groom.store import STORE, read_connection, reading, register_table, resilient


_DISPATCH_DDL = """
CREATE TABLE IF NOT EXISTS dispatch_items (
    item_id       TEXT PRIMARY KEY,
    queue         TEXT NOT NULL DEFAULT '',
    command       TEXT NOT NULL DEFAULT '',
    flow          TEXT NOT NULL DEFAULT '',
    launch_dir    TEXT NOT NULL DEFAULT '',
    params        TEXT NOT NULL DEFAULT '',
    status        TEXT NOT NULL DEFAULT 'pending',
    run_id        TEXT NOT NULL DEFAULT '',
    pid           INTEGER,
    exit_code     INTEGER,
    enqueued_at   REAL NOT NULL DEFAULT 0,
    started_at    REAL,
    ended_at      REAL,
    stop_requested INTEGER NOT NULL DEFAULT 0,
    machine       TEXT NOT NULL DEFAULT '',
    error         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS dispatch_queue_status ON dispatch_items(queue, status);
CREATE INDEX IF NOT EXISTS dispatch_recent ON dispatch_items(enqueued_at DESC);
"""

_DISPATCH_ADDED = (
    ("flow", "TEXT NOT NULL DEFAULT ''"),
    ("launch_dir", "TEXT NOT NULL DEFAULT ''"),
    ("stop_requested", "INTEGER NOT NULL DEFAULT 0"),
    ("machine", "TEXT NOT NULL DEFAULT ''"),
    ("error", "TEXT NOT NULL DEFAULT ''"),
)

register_table("dispatch_items", _DISPATCH_DDL, _DISPATCH_ADDED)

DISPATCH_PENDING = "pending"
DISPATCH_RUNNING = "running"
DISPATCH_DONE = "done"
DISPATCH_FAILED = "failed"


def _dispatch_row(row: sqlite3.Row) -> dict[str, Any]:
    """A row with ``params`` back as the object it was enqueued with."""
    record = dict(row)
    raw = record.get("params") or ""
    try:
        record["params"] = json.loads(raw) if raw else {}
    except ValueError:
        record["params"] = {}
    return record


@resilient
def dispatch_enqueue(
    item_id: str,
    *,
    queue: str,
    command: str,
    flow: str = "",
    launch_dir: str = "",
    params: dict[str, Any] | None = None,
    enqueued_at: float | None = None,
    machine: str = "",
) -> bool:
    """Record a new item as ``pending``, replacing an ended item of the same id; False when a live item holds it."""
    with STORE.writing() as conn:
        cursor = conn.execute(
            "INSERT INTO dispatch_items (item_id, queue, command, flow, launch_dir,"
            " params, status, run_id, pid, exit_code, enqueued_at, started_at, ended_at, stop_requested, machine, error)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, '', NULL, NULL, ?, NULL, NULL, 0, ?, '')"
            " ON CONFLICT(item_id) DO UPDATE SET queue = excluded.queue, command = excluded.command,"
            " flow = excluded.flow, launch_dir = excluded.launch_dir, params = excluded.params,"
            " status = excluded.status, run_id = '', pid = NULL, exit_code = NULL,"
            " enqueued_at = excluded.enqueued_at, started_at = NULL, ended_at = NULL, stop_requested = 0,"
            " machine = excluded.machine, error = ''"
            " WHERE dispatch_items.status NOT IN (?, ?)",
            (
                item_id,
                queue,
                command,
                flow,
                launch_dir,
                json.dumps(params or {}),
                DISPATCH_PENDING,
                float(enqueued_at if enqueued_at is not None else time.time()),
                machine,
                DISPATCH_PENDING,
                DISPATCH_RUNNING,
            ),
        )
        return cursor.rowcount > 0


@resilient
def dispatch_start(
    item_id: str,
    *,
    run_id: str = "",
    pid: int | None = None,
    started_at: float | None = None,
) -> None:
    """Flip a `pending` row to `running` — called by the thread launching the process."""
    with STORE.writing() as conn:
        conn.execute(
            "UPDATE dispatch_items SET status = ?, run_id = ?, pid = ?, started_at = ?"
            " WHERE item_id = ?",
            (
                DISPATCH_RUNNING,
                run_id,
                pid,
                float(started_at if started_at is not None else time.time()),
                item_id,
            ),
        )


@resilient
def dispatch_finish(
    item_id: str,
    *,
    status: str,
    exit_code: int | None = None,
    ended_at: float | None = None,
    error: str = "",
) -> bool:
    """Flip a row to a terminal state (`done` / `failed`) — but only if it is not terminal already."""
    with STORE.writing() as conn:
        cursor = conn.execute(
            "UPDATE dispatch_items SET status = ?, exit_code = ?, ended_at = ?, error = ?"
            " WHERE item_id = ? AND status IN (?, ?)",
            (
                status,
                exit_code,
                float(ended_at if ended_at is not None else time.time()),
                error,
                item_id,
                DISPATCH_PENDING,
                DISPATCH_RUNNING,
            ),
        )
        return cursor.rowcount > 0


@resilient
def dispatch_set_pid(item_id: str, pid: int | None) -> None:
    """Record the process a machine started for this item."""
    with STORE.writing() as conn:
        conn.execute("UPDATE dispatch_items SET pid = ? WHERE item_id = ?", (pid, item_id))


@resilient
def dispatch_requeue(item_id: str) -> None:
    """Put back to `pending` an item its machine never received."""
    with STORE.writing() as conn:
        conn.execute(
            "UPDATE dispatch_items SET status = ?, run_id = '', started_at = NULL WHERE item_id = ? AND status = ?",
            (DISPATCH_PENDING, item_id, DISPATCH_RUNNING),
        )


@resilient
def dispatch_mark_stop_requested(item_id: str) -> bool:
    """Record that the operator requested a stop on a currently `running` item."""
    with STORE.writing() as conn:
        cursor = conn.execute(
            "UPDATE dispatch_items SET stop_requested = 1 WHERE item_id = ? AND status = ?",
            (item_id, DISPATCH_RUNNING),
        )
        return cursor.rowcount > 0


@resilient
def dispatch_cancel_pending(item_id: str) -> bool:
    """Delete a still-`pending` item before it ever spawns a process."""
    with STORE.writing() as conn:
        cursor = conn.execute(
            "DELETE FROM dispatch_items WHERE item_id = ? AND status = ?",
            (item_id, DISPATCH_PENDING),
        )
        return cursor.rowcount > 0


@reading
def dispatch_get(item_id: str) -> dict[str, Any] | None:
    row = (
        read_connection()
        .execute("SELECT * FROM dispatch_items WHERE item_id = ?", (item_id,))
        .fetchone()
    )
    return _dispatch_row(row) if row is not None else None


@reading
def dispatch_list(queue: str, limit: int = 200) -> list[dict[str, Any]]:
    """Every item in this queue, newest first."""
    rows = read_connection().execute(
        "SELECT * FROM dispatch_items WHERE queue = ? ORDER BY enqueued_at DESC LIMIT ?",
        (queue, max(1, limit)),
    )
    return [_dispatch_row(row) for row in rows]


@reading
def dispatch_pending_for_queue(queue: str) -> list[dict[str, Any]]:
    """This queue's `pending` items, oldest first — the order they are launched in."""
    rows = read_connection().execute(
        "SELECT * FROM dispatch_items WHERE queue = ? AND status = ? ORDER BY enqueued_at ASC",
        (queue, DISPATCH_PENDING),
    )
    return [_dispatch_row(row) for row in rows]


@reading
def dispatch_pending_queues() -> list[str]:
    """Every queue that holds a `pending` item."""
    rows = read_connection().execute(
        "SELECT DISTINCT queue FROM dispatch_items WHERE status = ?", (DISPATCH_PENDING,)
    )
    return [str(row["queue"]) for row in rows]


@reading
def dispatch_running_for_queue(queue: str) -> list[dict[str, Any]]:
    """This queue's `running` items — its current occupancy."""
    rows = read_connection().execute(
        "SELECT * FROM dispatch_items WHERE queue = ? AND status = ? ORDER BY started_at ASC",
        (queue, DISPATCH_RUNNING),
    )
    return [_dispatch_row(row) for row in rows]


@reading
def dispatch_orphans() -> list[dict[str, Any]]:
    """Every row of this computer still claiming to be `running`, across every queue: what boot recovery re-checks."""
    rows = read_connection().execute(
        "SELECT * FROM dispatch_items WHERE status = ? AND machine = '' ORDER BY started_at ASC",
        (DISPATCH_RUNNING,),
    )
    return [_dispatch_row(row) for row in rows]


@reading
def dispatch_live_on(machine: str) -> list[dict[str, Any]]:
    """This machine's items still `pending` or `running`."""
    rows = read_connection().execute(
        "SELECT * FROM dispatch_items WHERE machine = ? AND status IN (?, ?) ORDER BY enqueued_at ASC",
        (machine, DISPATCH_PENDING, DISPATCH_RUNNING),
    )
    return [_dispatch_row(row) for row in rows]


@reading
def dispatch_ended_before(cutoff: float) -> int:
    """How many dispatch items ended before ``cutoff``."""
    return int(read_connection().execute(
        "SELECT COUNT(*) FROM dispatch_items WHERE ended_at < ?", (cutoff,)
    ).fetchone()[0])


@resilient
def dispatch_forget_ended(cutoff: float) -> int:
    """Delete the dispatch items that ended before ``cutoff``; rows removed."""
    with STORE.writing() as conn:
        return conn.execute("DELETE FROM dispatch_items WHERE ended_at < ?", (cutoff,)).rowcount
