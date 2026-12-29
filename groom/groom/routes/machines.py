from __future__ import annotations

import asyncio
from typing import Annotated, Any

from litestar import Response, delete, get, post
from litestar.params import PathParameter

from groom import dispatch_ledger, machine_dispatch, machine_link, machine_mirror, machines
from groom.dispatch_refusals import ControlFailed, MachineOffline
from groom.routes.gates import _workflow_by_run_id


@get("/api/machines", include_in_schema=False)
async def machines_list() -> dict:
    """Every registered machine, whether it is connected, and the workflows it last listed."""
    known = await asyncio.to_thread(machines.registered)
    connected = machine_link.connected()
    return {
        "machines": [
            {
                "name": machine.name,
                "connected": machine.name in connected,
                "last_seen": machine.last_seen,
                "workflows": [entry.model_dump(mode="json") for entry in machine.workflows.values()],
            }
            for machine in known.values()
        ]
    }


@post("/api/machines", include_in_schema=False)
async def machines_add(data: dict) -> Response:
    """Register a machine and hand over its token, which is shown this once."""
    name = str(data.get("name") or "")
    try:
        token = await asyncio.to_thread(machines.add, name)
    except machines.InvalidMachineName as refused:
        return Response(content={"ok": False, "error": str(refused)}, status_code=422)
    except machines.MachineTaken as refused:
        return Response(content={"ok": False, "error": str(refused)}, status_code=409)
    return Response(content={"ok": True, "name": name, "token": token}, status_code=201)


@delete("/api/machines/{name:str}", include_in_schema=False, status_code=200)
async def machines_remove(name: Annotated[str, PathParameter()]) -> Response:
    """Forget a machine, close its connection and fail the items it still had."""
    if not await asyncio.to_thread(machines.remove, name):
        return Response(content={"ok": False, "error": f"no such machine: {name}"}, status_code=404)
    await machine_link.disconnect(name)
    await asyncio.to_thread(machine_dispatch.abandon, name)
    return Response(content={"ok": True, "name": name}, status_code=200)


def _validate_control_request(raw: Any) -> tuple[dict[str, Any] | None, Response | None]:
    if not isinstance(raw, dict):
        return None, Response(content={"ok": False, "error": "request must be an object"}, status_code=422)
    action = raw.get("action")
    if not isinstance(action, str) or not action.strip():
        return None, Response(
            content={"ok": False, "error": "request requires a non-empty action"}, status_code=422
        )
    return dict(raw), None


async def _send_control(machine: str, run_id: str, request: dict[str, Any]) -> Response:
    try:
        reply = await asyncio.to_thread(machine_dispatch.control, machine, run_id, request)
    except MachineOffline as refused:
        return Response(content={"ok": False, "error": str(refused)}, status_code=409)
    except ControlFailed as refused:
        message = str(refused)
        status = 404 if message.startswith("no such run:") else 502
        return Response(content={"ok": False, "error": message}, status_code=status)
    return Response(content={"ok": True, "reply": reply}, status_code=200)


def _machine_for_run(run_id: str) -> str:
    row = dispatch_ledger.dispatch_get(run_id)
    if row is not None and row.get("machine"):
        return str(row["machine"])
    wf = _workflow_by_run_id(run_id)
    if wf is not None and wf.runs_volume:
        return machine_mirror.machine_of(wf.runs_volume)
    return ""


@post("/api/machines/{name:str}/control", include_in_schema=False)
async def machines_control(name: Annotated[str, PathParameter()], data: dict) -> Response:
    """Forward one workhorse control request to a run hosted on ``name``."""
    known = await asyncio.to_thread(machines.registered)
    if name not in known:
        return Response(content={"ok": False, "error": f"no such machine: {name}"}, status_code=404)
    run_id = str(data.get("run_id") or "").strip()
    if not run_id:
        return Response(content={"ok": False, "error": "run_id is required"}, status_code=422)
    req, error = _validate_control_request(data.get("request"))
    if error is not None or req is None:
        return error or Response(content={"ok": False, "error": "invalid request"}, status_code=422)
    return await _send_control(name, run_id, req)


@post("/api/run/{run_id:str}/control", include_in_schema=False)
async def run_control(run_id: Annotated[str, PathParameter()], data: dict) -> Response:
    """Forward one workhorse control request to a remote run identified by ``run_id``."""
    machine = await asyncio.to_thread(_machine_for_run, run_id)
    if not machine:
        return Response(content={"ok": False, "error": f"no such remote run: {run_id}"}, status_code=404)
    raw = data.get("request") if "request" in data else data
    req, error = _validate_control_request(raw)
    if error is not None or req is None:
        return error or Response(content={"ok": False, "error": "invalid request"}, status_code=422)
    return await _send_control(machine, run_id, req)
