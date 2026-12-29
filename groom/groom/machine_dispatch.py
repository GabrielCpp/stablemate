"""Dispatch items that run on another machine: starting, stopping and closing them over its link."""

from __future__ import annotations

import logging
from typing import Any

from workhorse.catalog import CatalogEntry

from groom import dispatch_ledger, live, machine_link, machine_mirror, machines
from groom.dispatch_refusals import ControlFailed, MachineOffline, NotOnMachine, UnknownMachine
from groom.machine_frames import Control, Start, Stop

logger = logging.getLogger(__name__)


def workflow_on(machine: str, workflow: str) -> CatalogEntry:
    """The workflow as this machine last listed it."""
    known = machines.registered().get(machine)
    if known is None:
        raise UnknownMachine(machine)
    entry = known.workflows.get(workflow)
    if entry is None:
        raise NotOnMachine(workflow, machine)
    return entry


def start(row: dict[str, Any]) -> bool:
    """Send a claimed item to its machine. False when the machine refused it, which ends the item. An item its machine did not answer for goes back to pending."""
    item_id = str(row["item_id"])
    machine = str(row["machine"])
    try:
        machine_mirror.mirror_dir(machine, str(row["queue"]), item_id).mkdir(parents=True, exist_ok=True)
        reply = machine_link.ask(
            machine,
            Start(
                id=0,
                run_id=item_id,
                workflow=str(row["queue"]),
                launch_dir=str(row["launch_dir"]),
                params=dict(row.get("params") or {}),
                attempt=float(row["enqueued_at"]),
            ),
        )
    except MachineOffline:
        logger.warning("dispatch: %s left before it took %s; the item waits", machine, item_id)
        dispatch_ledger.dispatch_requeue(item_id)
        live.bump_threadsafe("dispatch")
        return True
    if reply.ok:
        dispatch_ledger.dispatch_set_pid(item_id, reply.pid)
    else:
        _fail(item_id, reply.error)
    live.bump_threadsafe("dispatch")
    return reply.ok


def stop(row: dict[str, Any]) -> bool:
    """Ask the item's machine to send it Ctrl-C. False when the machine no longer runs it."""
    return machine_link.ask(str(row["machine"]), Stop(id=0, run_id=str(row["item_id"]))).ok


def control(machine: str, run_id: str, request: dict[str, Any]) -> dict[str, Any]:
    """Forward one control request to a run on ``machine`` and return its reply payload."""
    reply = machine_link.ask(machine, Control(id=0, run_id=run_id, request=dict(request)))
    if not reply.ok:
        raise ControlFailed(reply.error or f"{machine} could not control {run_id}")
    return dict(reply.payload)


def finish(item_id: str, code: int | None, ended_at: float) -> None:
    """Close an item whose run ended on its machine."""
    ended = dispatch_ledger.DISPATCH_DONE if code == 0 else dispatch_ledger.DISPATCH_FAILED
    dispatch_ledger.dispatch_finish(item_id, status=ended, exit_code=code, ended_at=ended_at)
    live.bump_threadsafe("dispatch")


def reconcile(machine: str, held: set[str]) -> None:
    """Settle the running items a returning machine does not hold: one it never confirmed waits again, one it lost has failed."""
    for row in dispatch_ledger.dispatch_live_on(machine):
        item_id = str(row["item_id"])
        if row["status"] != dispatch_ledger.DISPATCH_RUNNING or item_id in held:
            continue
        if row["pid"] is None:
            dispatch_ledger.dispatch_requeue(item_id)
        else:
            _fail(item_id, f"{machine} no longer holds this run")
    live.bump_threadsafe("dispatch")


def abandon(machine: str) -> None:
    """Fail every live item of a machine that was removed."""
    for row in dispatch_ledger.dispatch_live_on(machine):
        _fail(str(row["item_id"]), f"machine {machine} was removed")
    live.bump_threadsafe("dispatch")


def _fail(item_id: str, error: str) -> None:
    dispatch_ledger.dispatch_finish(
        item_id, status=dispatch_ledger.DISPATCH_FAILED, exit_code=None, error=error
    )
