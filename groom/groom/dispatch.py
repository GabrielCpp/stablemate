"""groom's dispatch queues: named, config-declared lanes that launch a workflow console script per enqueued item, capped at each queue's own concurrency."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Any

from workhorse.config_run import AgentResilience
from workhorse.runner.process import ProcessSupervisor

from groom import dispatch_ledger, live, procs, store
from groom.settings import DispatchQueueSettings, resolve_dispatch_queues

logger = logging.getLogger(__name__)

EXIT_DIR = "dispatch-exits"
ORPHAN_POLL_S = 0.1


class UnknownQueue(Exception):
    """Enqueued against a name with no ``[groom.dispatch.<name>]`` entry."""


_SLOTS: dict[str, threading.Semaphore] = {}
_OWNED: set[str] = set()
_SLOTS_LOCK = threading.Lock()
_WATCHER_STOP = threading.Event()


def reset() -> None:
    """Forget every queue's slot and stop any orphan watchers — for tests, and a fresh process."""
    global _WATCHER_STOP
    with _SLOTS_LOCK:
        _WATCHER_STOP.set()
        _WATCHER_STOP = threading.Event()
        _SLOTS.clear()
        _OWNED.clear()


def _slot(queue: str, concurrency: int) -> threading.Semaphore:
    """The semaphore for this queue, creating it at its configured size on first use."""
    with _SLOTS_LOCK:
        existing = _SLOTS.get(queue)
        if existing is None:
            occupied = len(dispatch_ledger.dispatch_running_for_queue(queue))
            existing = threading.Semaphore(max(0, concurrency - occupied))
            _SLOTS[queue] = existing
        return existing


def queues() -> dict[str, DispatchQueueSettings]:
    """Every configured queue, keyed by name."""
    try:
        return resolve_dispatch_queues()
    except Exception:
        logger.warning("dispatch: could not read the dispatch queue config")
        return {}


def exit_dir() -> Path:
    """Where detached dispatch runners write exit receipts across groom restarts."""
    return store.db_path().parent / EXIT_DIR


def _exit_receipt_path(item_id: str) -> Path:
    return exit_dir() / f"{item_id}.json"


def _consume_exit_receipt(item_id: str) -> tuple[int | None, float | None]:
    path = _exit_receipt_path(item_id)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None
    finally:
        path.unlink(missing_ok=True)
    if not isinstance(payload, dict):
        return None, None
    raw_code = payload.get("exit_code")
    raw_ended = payload.get("ended_at")
    code = raw_code if isinstance(raw_code, int) and not isinstance(raw_code, bool) else None
    ended_at = (
        float(raw_ended)
        if isinstance(raw_ended, int | float) and not isinstance(raw_ended, bool)
        else None
    )
    return code, ended_at


def _resolve_worktree_flag(raw: Any, *, default: bool = True) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().lower()
    if not text:
        return default
    return text not in {"false", "0", "no", "off"}


def _launch(item_id: str, command: str, params: dict[str, Any]) -> subprocess.Popen[str]:
    """Spawn ``<command> run --params <json> --run-id <item_id>`` (with ``--worktree`` by default) inside a co-grouped receipt wrapper so its exit code survives a groom restart."""
    launch_params = dict(params)
    cli = str(launch_params.pop("cli", "") or "").strip()
    use_worktree = _resolve_worktree_flag(launch_params.pop("worktree", None), default=True)
    receipt = _exit_receipt_path(item_id)
    receipt.unlink(missing_ok=True)
    argv = [
        sys.executable,
        "-m",
        "groom.dispatch_runner",
        str(receipt),
        command,
        "run",
        "--params",
        json.dumps(launch_params),
        "--run-id",
        item_id,
    ]
    if cli:
        argv.extend(["--cli", cli])
    if use_worktree:
        argv.append("--worktree")
    supervisor = ProcessSupervisor()
    return supervisor.spawn(
        argv,
        f"dispatch:{item_id}",
        resilience=AgentResilience(),
        cwd=os.getcwd(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        text=True,
    )


def _finish_owned(
    item_id: str,
    queue: str,
    *,
    code: int | None,
    ended_at: float | None,
    slot: threading.Semaphore | None,
) -> None:
    status = dispatch_ledger.DISPATCH_DONE if code == 0 else dispatch_ledger.DISPATCH_FAILED
    if not dispatch_ledger.dispatch_finish(item_id, status=status, exit_code=code, ended_at=ended_at):
        return
    live.bump_threadsafe("dispatch")
    if slot is not None:
        slot.release()
    _drain(queue)


def _claim_owner(item_id: str) -> bool:
    with _SLOTS_LOCK:
        if item_id in _OWNED:
            return False
        _OWNED.add(item_id)
        return True


def _release_owner(item_id: str) -> None:
    with _SLOTS_LOCK:
        _OWNED.discard(item_id)


def _own(item_id: str, queue: str, proc: subprocess.Popen[str], slot: threading.Semaphore) -> None:
    """Wait on the item's process, flip its row, and free the queue's slot."""
    _claim_owner(item_id)

    def _wait() -> None:
        try:
            waited_code: int | None = None
            try:
                waited_code = proc.wait()
            except Exception:
                logger.exception("dispatch: lost the process for %s/%s", queue, item_id)
            receipt_code, ended_at = _consume_exit_receipt(item_id)
            code = receipt_code if receipt_code is not None else waited_code
            _finish_owned(item_id, queue, code=code, ended_at=ended_at, slot=slot)
        finally:
            _release_owner(item_id)

    threading.Thread(target=_wait, name=f"dispatch-own-{item_id}", daemon=True).start()


def _own_orphan(
    item_id: str,
    queue: str,
    pid: int,
    slot: threading.Semaphore | None,
    stop_event: threading.Event,
) -> None:
    """Poll an inherited pid across a groom restart until it exits, then reconcile its row and drain the queue."""
    if not _claim_owner(item_id):
        return

    def _watch() -> None:
        try:
            while procs.alive(pid):
                if stop_event.wait(ORPHAN_POLL_S):
                    return
            if stop_event.is_set():
                return
            code, ended_at = _consume_exit_receipt(item_id)
            _finish_owned(item_id, queue, code=code, ended_at=ended_at, slot=slot)
        finally:
            _release_owner(item_id)

    threading.Thread(target=_watch, name=f"dispatch-orphan-{item_id}", daemon=True).start()


def enqueue(queue: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Record a new item as `pending` and try to launch it immediately."""
    settings = queues().get(queue)
    if settings is None:
        raise UnknownQueue(queue)
    item_id = uuid.uuid4().hex[:12]
    expanded = _apply_templates(settings, params or {})
    dispatch_ledger.dispatch_enqueue(item_id, queue=queue, command=settings.command, params=expanded)
    live.bump_threadsafe("dispatch")
    _drain(queue)
    return dispatch_ledger.dispatch_get(item_id) or {}


def _apply_templates(
    settings: DispatchQueueSettings, params: dict[str, Any]
) -> dict[str, Any]:
    """Expand each param whose queue-config field declares a ``template``."""
    result = dict(params)
    for param in settings.params:
        if not param.template:
            continue
        value = result.get(param.name)
        if value is None:
            continue
        result[param.name] = param.template.replace("{value}", str(value))
    return result


def _drain(queue: str) -> None:
    """Launch as many `pending` items on this queue as its free slots allow."""
    settings = queues().get(queue)
    if settings is None:
        return
    slot = _slot(queue, settings.concurrency)
    for row in dispatch_ledger.dispatch_pending_for_queue(queue):
        if not slot.acquire(blocking=False):
            return
        item_id = str(row.get("item_id") or "")
        launch_params = dict(row.get("params") or {})
        if "worktree" not in launch_params and not settings.worktree:
            launch_params["worktree"] = False
        try:
            proc = _launch(item_id, settings.command, launch_params)
        except Exception:
            logger.exception("dispatch: could not launch %s/%s", queue, item_id)
            slot.release()
            dispatch_ledger.dispatch_finish(item_id, status=dispatch_ledger.DISPATCH_FAILED, exit_code=None)
            live.bump_threadsafe("dispatch")
            continue
        dispatch_ledger.dispatch_start(item_id, run_id=item_id, pid=proc.pid)
        live.bump_threadsafe("dispatch")
        _own(item_id, queue, proc, slot)


def cancel_pending(item_id: str) -> bool:
    """Drop a still-`pending` item before it ever spawns anything."""
    dropped = dispatch_ledger.dispatch_cancel_pending(item_id)
    if dropped:
        live.bump_threadsafe("dispatch")
    return dropped


def stop(item_id: str) -> bool:
    """Interrupt a running item's process group the way Ctrl-C does, kill it if it does not end, and flip its row to `cancelled`."""
    row = dispatch_ledger.dispatch_get(item_id)
    if row is None or row.get("status") != dispatch_ledger.DISPATCH_RUNNING:
        return False
    queue = str(row.get("queue") or "")
    settings = queues().get(queue)
    slot = _slot(queue, settings.concurrency) if settings is not None else None
    procs.interrupt_group(row.get("pid"))
    won = dispatch_ledger.dispatch_finish(item_id, status=dispatch_ledger.DISPATCH_CANCELLED, exit_code=None)
    _exit_receipt_path(item_id).unlink(missing_ok=True)
    if not won:
        return False
    live.bump_threadsafe("dispatch")
    if settings is not None and slot is not None:
        if len(dispatch_ledger.dispatch_running_for_queue(queue)) < settings.concurrency:
            slot.release()
        _drain(queue)
    return True


def recover_orphans() -> int:
    """Reconcile ended `running` rows, re-attach watchers to surviving ones, and drain configured queues."""
    stop_event = _WATCHER_STOP
    closed = 0
    alive_rows: list[dict[str, Any]] = []
    for row in dispatch_ledger.dispatch_orphans():
        item_id = str(row.get("item_id") or "")
        if not item_id:
            continue
        if procs.alive(row.get("pid")):
            alive_rows.append(row)
            continue
        code, ended_at = _consume_exit_receipt(item_id)
        status = dispatch_ledger.DISPATCH_DONE if code == 0 else dispatch_ledger.DISPATCH_FAILED
        if dispatch_ledger.dispatch_finish(item_id, status=status, exit_code=code, ended_at=ended_at):
            closed += 1
    if closed:
        live.bump_threadsafe("dispatch")
    configured = queues()
    leased_per_queue: dict[str, int] = {}
    for row in alive_rows:
        item_id = str(row.get("item_id") or "")
        queue = str(row.get("queue") or "")
        pid = int(row["pid"])
        settings = configured.get(queue)
        slot: threading.Semaphore | None = None
        if settings is not None:
            candidate = _slot(queue, settings.concurrency)
            taken = leased_per_queue.get(queue, 0)
            if taken < settings.concurrency:
                slot = candidate
                leased_per_queue[queue] = taken + 1
        _own_orphan(item_id, queue, pid, slot, stop_event)
    for name in configured:
        _drain(name)
    return closed


def queue_status() -> list[dict[str, Any]]:
    """Every configured queue with its concurrency and current occupancy — the whole answer to `GET /api/dispatch/queues` in one place, off the route module."""
    result = []
    for name, settings in sorted(queues().items()):
        running = dispatch_ledger.dispatch_running_for_queue(name)
        result.append(
            {
                "name": name,
                "command": settings.command,
                "concurrency": settings.concurrency,
                "worktree": settings.worktree,
                "running": len(running),
                "params": [param.as_dict() for param in settings.params],
            }
        )
    return result
