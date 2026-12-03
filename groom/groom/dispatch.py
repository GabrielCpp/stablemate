"""groom's dispatch queues: one per installed workflow, each started at its own concurrency and read from the workflow's own catalog entry."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from workhorse.catalog import CatalogEntry
from workhorse.config_run import AgentResilience
from workhorse.runner.process import ProcessSupervisor

from groom import catalog, dispatch_ledger, live, procs, state, status, store
from groom.settings import resolve_dispatch_concurrency

logger = logging.getLogger(__name__)

EXIT_DIR = "dispatch-exits"
ORPHAN_POLL_S = 0.1
INTERRUPTED_EXIT = 130


class UnknownWorkflow(Exception):
    """Enqueued against a workflow that is not installed."""

    def __init__(self, name: str) -> None:
        super().__init__(f"no such workflow: {name}")
        self.name = name


class UnknownItem(Exception):
    """An item id that does not exist under the workflow the call named."""

    def __init__(self, item_id: str, workflow: str) -> None:
        super().__init__(f"no such item on {workflow}: {item_id}")
        self.item_id = item_id
        self.workflow = workflow


class InvalidParams(Exception):
    """Params the workflow does not declare, or required ones the call left out."""

    def __init__(self, unknown: list[str], missing: list[str]) -> None:
        reasons = []
        if unknown:
            reasons.append("unknown param: " + ", ".join(unknown))
        if missing:
            reasons.append("missing param: " + ", ".join(missing))
        super().__init__("; ".join(reasons))
        self.unknown = unknown
        self.missing = missing


class InvalidLaunchDir(Exception):
    """A launch directory that is not an existing directory."""

    def __init__(self, launch_dir: str) -> None:
        super().__init__(f"launch_dir is not a directory: {launch_dir}")
        self.launch_dir = launch_dir


_OWNED: set[str] = set()
_OWNED_LOCK = threading.Lock()
_DRAIN_LOCK = threading.Lock()
_WATCHER_STOP = threading.Event()


def reset() -> None:
    """Stop any orphan watchers and forget the catalog — for tests, and a fresh process."""
    global _WATCHER_STOP
    with _OWNED_LOCK:
        _WATCHER_STOP.set()
        _WATCHER_STOP = threading.Event()
        _OWNED.clear()
    catalog.reset()


def queues() -> dict[str, CatalogEntry]:
    """Every installed workflow, keyed by name."""
    return catalog.load()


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


def _launch(
    item_id: str, command: str, flow: str, launch_dir: str, params: dict[str, Any]
) -> subprocess.Popen[str]:
    """Spawn ``<command> run [<flow>] --params <json> --run-id <item_id>`` in ``launch_dir``, inside a co-grouped receipt wrapper so its exit code survives a groom restart."""
    receipt = _exit_receipt_path(item_id)
    receipt.unlink(missing_ok=True)
    argv = [sys.executable, "-m", "groom.dispatch_runner", str(receipt), command, "run"]
    if flow and flow != "default":
        argv.append(flow)
    argv.extend(["--params", json.dumps(params), "--run-id", item_id])
    supervisor = ProcessSupervisor()
    return supervisor.spawn(
        argv,
        f"dispatch:{item_id}",
        resilience=AgentResilience(),
        cwd=launch_dir or None,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        text=True,
    )


def _finish_owned(item_id: str, queue: str, *, code: int | None, ended_at: float | None) -> None:
    status_ = dispatch_ledger.DISPATCH_DONE if code == 0 else dispatch_ledger.DISPATCH_FAILED
    if not dispatch_ledger.dispatch_finish(item_id, status=status_, exit_code=code, ended_at=ended_at):
        return
    live.bump_threadsafe("dispatch")
    _drain(queue)


def _claim_owner(item_id: str) -> bool:
    with _OWNED_LOCK:
        if item_id in _OWNED:
            return False
        _OWNED.add(item_id)
        return True


def _release_owner(item_id: str) -> None:
    with _OWNED_LOCK:
        _OWNED.discard(item_id)


def _own(item_id: str, queue: str, proc: subprocess.Popen[str]) -> None:
    """Wait on the item's process and flip its row when it ends."""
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
            _finish_owned(item_id, queue, code=code, ended_at=ended_at)
        finally:
            _release_owner(item_id)

    threading.Thread(target=_wait, name=f"dispatch-own-{item_id}", daemon=True).start()


def _own_orphan(item_id: str, queue: str, pid: int, stop_event: threading.Event) -> None:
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
            _finish_owned(item_id, queue, code=code, ended_at=ended_at)
        finally:
            _release_owner(item_id)

    threading.Thread(target=_watch, name=f"dispatch-orphan-{item_id}", daemon=True).start()


def _present(value: Any) -> bool:
    return value is not None and not (isinstance(value, str) and not value.strip())


def enqueue(workflow: str, params: dict[str, Any] | None, launch_dir: str) -> dict[str, Any]:
    """Record a new item as `pending`, start it when its workflow has room, and return the row with its run id."""
    entry = queues().get(workflow)
    if entry is None:
        raise UnknownWorkflow(workflow)
    given = params or {}
    declared = {param.name: param for param in entry.params}
    unknown = sorted(name for name in given if name not in declared)
    missing = sorted(
        name for name, param in declared.items() if param.required and not _present(given.get(name))
    )
    if unknown or missing:
        raise InvalidParams(unknown, missing)
    if not launch_dir or not Path(launch_dir).is_dir():
        raise InvalidLaunchDir(launch_dir)
    item_id = uuid.uuid4().hex[:12]
    dispatch_ledger.dispatch_enqueue(
        item_id,
        queue=workflow,
        command=entry.command,
        flow=entry.flow,
        launch_dir=launch_dir,
        params=given,
    )
    live.bump_threadsafe("dispatch")
    _drain(workflow)
    row = dispatch_ledger.dispatch_get(item_id) or {}
    row["run_id"] = item_id
    return row


def _drain(workflow: str) -> None:
    """Launch pending items of this workflow while fewer than its concurrency are running."""
    with _DRAIN_LOCK:
        cap = resolve_dispatch_concurrency(workflow)
        running = len(dispatch_ledger.dispatch_running_for_queue(workflow))
        for row in dispatch_ledger.dispatch_pending_for_queue(workflow):
            if running >= cap:
                return
            item_id = str(row.get("item_id") or "")
            try:
                proc = _launch(
                    item_id,
                    str(row.get("command") or ""),
                    str(row.get("flow") or ""),
                    str(row.get("launch_dir") or ""),
                    dict(row.get("params") or {}),
                )
            except Exception:
                logger.exception("dispatch: could not launch %s/%s", workflow, item_id)
                dispatch_ledger.dispatch_finish(item_id, status=dispatch_ledger.DISPATCH_FAILED, exit_code=None)
                live.bump_threadsafe("dispatch")
                continue
            dispatch_ledger.dispatch_start(item_id, run_id=item_id, pid=proc.pid)
            live.bump_threadsafe("dispatch")
            _own(item_id, workflow, proc)
            running += 1


def drain_all() -> None:
    """Start pending items of every workflow that holds some, as far as each one's concurrency now allows."""
    for workflow in dispatch_ledger.dispatch_pending_queues():
        _drain(workflow)


def _item_of(item_id: str, workflow: str) -> dict[str, Any]:
    row = dispatch_ledger.dispatch_get(item_id)
    if row is None or row.get("queue") != workflow:
        raise UnknownItem(item_id, workflow)
    return row


def cancel_pending(item_id: str, workflow: str) -> bool:
    """Delete a still-`pending` item before it ever spawns anything."""
    _item_of(item_id, workflow)
    dropped = dispatch_ledger.dispatch_cancel_pending(item_id)
    if dropped:
        live.bump_threadsafe("dispatch")
    return dropped


def stop(item_id: str, workflow: str) -> bool:
    """Send a running item's process group the signal Ctrl-C sends, and leave its row to the thread that owns it."""
    row = _item_of(item_id, workflow)
    if row.get("status") != dispatch_ledger.DISPATCH_RUNNING:
        return False
    procs.interrupt_group(row.get("pid"))
    return True


def recover_orphans() -> int:
    """Reconcile ended `running` rows, re-attach watchers to surviving ones, and start pending items."""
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
        status_ = dispatch_ledger.DISPATCH_DONE if code == 0 else dispatch_ledger.DISPATCH_FAILED
        if dispatch_ledger.dispatch_finish(item_id, status=status_, exit_code=code, ended_at=ended_at):
            closed += 1
    if closed:
        live.bump_threadsafe("dispatch")
    for row in alive_rows:
        _own_orphan(str(row.get("item_id") or ""), str(row.get("queue") or ""), int(row["pid"]), stop_event)
    drain_all()
    return closed


def item_state(row: dict[str, Any]) -> str:
    """What an item shows: pending until it starts, then its run's own state, else what its process says."""
    if row.get("status") == dispatch_ledger.DISPATCH_PENDING:
        return "pending"
    telemetry = state.RUNS.get(str(row.get("item_id") or ""))
    if telemetry is not None:
        return status.label_of(status.of_run(telemetry, time.time(), telemetry.wait_kind))
    if row.get("status") == dispatch_ledger.DISPATCH_RUNNING and procs.alive(row.get("pid")):
        return status.label_of(status.RunStatus.ALIVE)
    code = row.get("exit_code")
    if code == INTERRUPTED_EXIT:
        return status.label_of(status.RunStatus.INTERRUPTED)
    return status.label_of(status.RunStatus.DONE if code == 0 else status.RunStatus.FAILED)


def items(workflow: str, limit: int = 200) -> list[dict[str, Any]]:
    """This workflow's items, newest first, each with its state."""
    return [{**row, "state": item_state(row)} for row in dispatch_ledger.dispatch_list(workflow, limit)]


def queue_status() -> list[dict[str, Any]]:
    """Every installed workflow with its concurrency, occupancy and params — the whole answer to `GET /api/dispatch/queues`."""
    result = []
    for name, entry in sorted(queues().items()):
        result.append(
            {
                "name": name,
                "command": entry.command,
                "flow": entry.flow,
                "concurrency": resolve_dispatch_concurrency(name),
                "running": len(dispatch_ledger.dispatch_running_for_queue(name)),
                "pending": len(dispatch_ledger.dispatch_pending_for_queue(name)),
                "params": [param.model_dump(mode="json") for param in entry.params],
            }
        )
    return result
