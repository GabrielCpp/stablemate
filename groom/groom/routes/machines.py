from __future__ import annotations

import asyncio
from typing import Annotated

from litestar import Response, delete, get, post
from litestar.params import PathParameter

from groom import machine_dispatch, machine_link, machines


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
