from __future__ import annotations

import asyncio
from typing import Annotated

from litestar import Response, delete, get, post
from litestar.params import PathParameter

from groom import (
    attend,
    attend_ledger,
    attend_transcript,
    dispatch,
    dispatch_refusals,
    live,
    settings,
)
from groom.settings import (
    AttendSettings,
    InvalidAttendSettings,
    validate_attend_choice,
    write_attend_mode,
    write_attend_settings,
)
from workhorse._vendor.stablemate_core.config import ConfigError


@get("/api/attend/queue", include_in_schema=False)
async def attend_queue() -> dict:
    """Every run currently waiting on an attendant, oldest first — the whole fleet."""
    return {"mode": attend.mode(), "jobs": attend.queue()}


@get("/api/attend/sessions", include_in_schema=False)
async def attend_sessions() -> dict:
    """The attendance log: the latest 200, newest first."""
    rows = await asyncio.to_thread(attend_ledger.attend_recent, 200)
    return {"mode": attend.mode(), "sessions": rows}


@get("/api/attend/sessions/{session_id:str}", include_in_schema=False)
async def attend_session(session_id: Annotated[str, PathParameter()]) -> dict:
    """One attendance, rendered as a conversation — not as JSON."""
    row = await asyncio.to_thread(attend_ledger.attend_by_session, session_id)
    cli = str((row or {}).get("cli") or "")
    await asyncio.to_thread(attend_transcript.ensure_body, session_id, cli)
    rendered = await asyncio.to_thread(attend_transcript.render_session, session_id)
    workspace = str((row or {}).get("workspace") or "")
    rendered["resume"] = attend_transcript.resume_command(cli, session_id, workspace)
    rendered["record"] = row
    rendered["attempts"] = list((row or {}).get("session_ids") or [])
    return rendered


@post("/api/attend/sessions/{job_id:str}/stop", include_in_schema=False)
async def attend_stop(job_id: Annotated[str, PathParameter()]) -> dict:
    """Kill this attendant and hand its run back to the operator's own terminal."""
    stopped = await asyncio.to_thread(attend.stop, job_id)
    live.mark_fleet()
    return {"ok": stopped}


@get("/api/settings/attend", include_in_schema=False)
async def attend_settings_get() -> dict:
    """The effective attend settings, and where each value came from."""
    return (await asyncio.to_thread(attend.settings)).as_dict()


@post("/api/settings/attend", include_in_schema=False)
async def attend_settings_post(data: dict) -> dict | Response:
    """Update attendant mode, harness, and optional profile, persisted to the unified home config."""
    current = await asyncio.to_thread(attend.settings)
    if "enabled" in data:
        enabled = bool(data.get("enabled"))
        wanted_mode = (current.last_mode or attend.HEADLESS) if enabled else attend.OFF
        wanted_last = current.last_mode if wanted_mode == attend.OFF else wanted_mode
    else:
        wanted_mode = current.mode
        wanted_last = current.last_mode

    has_cli = "cli" in data
    has_profile = "profile" in data
    if has_cli:
        raw_cli = data.get("cli")
        if not isinstance(raw_cli, str):
            return _refusal("Harness must be a string.", 422)
        chosen_cli = raw_cli.strip().lower()
    else:
        chosen_cli = current.cli
    if has_profile:
        raw_profile = data.get("profile")
        if not isinstance(raw_profile, str):
            return _refusal("Profile must be a string.", 422)
        chosen_profile = raw_profile.strip()
    elif has_cli and chosen_cli != current.cli:
        allowed_for_cli = current.profiles.get(chosen_cli, ())
        chosen_profile = current.profile if current.profile in allowed_for_cli else ""
    else:
        chosen_profile = current.profile

    if not has_cli and not has_profile and wanted_mode == attend.OFF:
        await asyncio.to_thread(write_attend_mode, wanted_mode, wanted_last)
        live.mark_fleet()
        return (await asyncio.to_thread(attend.settings)).as_dict()

    try:
        chosen_cli, chosen_profile = await asyncio.to_thread(
            validate_attend_choice, chosen_cli, chosen_profile
        )
    except InvalidAttendSettings as refused:
        return _refusal(str(refused), 422)

    updated = AttendSettings(
        mode=wanted_mode,
        last_mode=wanted_last,
        cli=chosen_cli,
        profile=chosen_profile,
        deny=current.deny,
    )
    await asyncio.to_thread(write_attend_settings, updated)
    live.mark_fleet()
    return (await asyncio.to_thread(attend.settings)).as_dict()


@get("/api/dispatch/queues", include_in_schema=False)
async def dispatch_queues() -> dict:
    """Every available workflow, with its concurrency, occupancy, params, default launch dir, and any config error."""
    rows = await asyncio.to_thread(dispatch.queue_status)
    default_dir = await asyncio.to_thread(settings.default_launch_dir)
    err = await asyncio.to_thread(settings.config_error)
    body: dict[str, object] = {"queues": rows, "default_launch_dir": default_dir}
    if err:
        body["config_error"] = err
    return body


@post("/api/dispatch/reload", include_in_schema=False)
async def dispatch_reload() -> dict:
    """Clear the catalog cache, drain pending queues against current config, and return fresh queues."""
    rows = await asyncio.to_thread(dispatch.reload_queues)
    default_dir = await asyncio.to_thread(settings.default_launch_dir)
    err = await asyncio.to_thread(settings.config_error)
    live.mark_fleet()
    body: dict[str, object] = {"ok": True, "queues": rows, "default_launch_dir": default_dir}
    if err:
        body["config_error"] = err
    return body


@post("/api/dispatch/workflows", include_in_schema=False)
async def dispatch_add_workflow(data: dict) -> Response:
    """Register an external workflow executable by path."""
    path = str(data.get("path") or "")
    try:
        added = await asyncio.to_thread(dispatch.add_workflow, path)
    except (dispatch_refusals.InvalidWorkflowPath, ConfigError) as refused:
        return _refusal(str(refused), 422)
    live.mark_fleet()
    return Response(content={"ok": True, **added}, status_code=201)


@delete("/api/dispatch/workflows/{workflow:str}", include_in_schema=False, status_code=200)
async def dispatch_remove_workflow(workflow: Annotated[str, PathParameter()]) -> Response:
    """Unregister a manually added external workflow."""
    try:
        removed = await asyncio.to_thread(dispatch.remove_workflow, workflow)
    except ConfigError as refused:
        return _refusal(str(refused), 422)
    if not removed:
        return _refusal(f"workflow is not manually registered: {workflow}", 404)
    live.mark_fleet()
    return Response(content={"ok": True, "workflow": workflow}, status_code=200)


def _refusal(error: str, status_code: int, **extra: object) -> Response:
    return Response(content={"ok": False, "error": error, **extra}, status_code=status_code)


@post("/api/dispatch/{workflow:str}/items", include_in_schema=False)
async def dispatch_enqueue(workflow: Annotated[str, PathParameter()], data: dict) -> Response:
    """Enqueue one item onto this workflow's queue."""
    params = data.get("params") if isinstance(data.get("params"), dict) else {}
    launch_dir = str(data.get("launch_dir") or "")
    run_id = str(data.get("run_id") or "")
    machine = str(data.get("machine") or "")
    try:
        item = await asyncio.to_thread(dispatch.enqueue, workflow, params, launch_dir, run_id, machine)
    except (
        dispatch_refusals.UnknownWorkflow,
        dispatch_refusals.UnknownMachine,
        dispatch_refusals.NotOnMachine,
    ) as refused:
        return _refusal(str(refused), 404)
    except dispatch_refusals.InvalidParams as refused:
        return _refusal(
            str(refused),
            422,
            unknown=refused.unknown,
            missing=refused.missing,
            invalid=refused.invalid,
        )
    except (
        dispatch_refusals.InvalidLaunchDir,
        dispatch_refusals.InvalidRunId,
        dispatch_refusals.RemoteDirMissing,
    ) as refused:
        return _refusal(str(refused), 422, unknown=[], missing=[], invalid={})
    except dispatch_refusals.RunIdTaken as refused:
        return _refusal(str(refused), 409)
    live.mark_fleet()
    return Response(content={"ok": True, "item": item, "run_id": item["run_id"]}, status_code=201)


@get("/api/dispatch/{workflow:str}/items", include_in_schema=False)
async def dispatch_items(workflow: Annotated[str, PathParameter()]) -> dict:
    """This workflow's items, newest first, each with its state: the latest 200, the cap `attend_sessions` uses."""
    return {"items": await asyncio.to_thread(dispatch.items, workflow, 200)}


@delete("/api/dispatch/{workflow:str}/items/{item_id:str}", include_in_schema=False, status_code=200)
async def dispatch_delete(
    workflow: Annotated[str, PathParameter()], item_id: Annotated[str, PathParameter()]
) -> Response:
    """Delete a still-`pending` item before it ever spawns."""
    try:
        dropped = await asyncio.to_thread(dispatch.cancel_pending, item_id, workflow)
    except dispatch_refusals.UnknownItem as refused:
        return _refusal(str(refused), 404)
    return Response(content={"ok": dropped}, status_code=200)


@post("/api/dispatch/{workflow:str}/items/{item_id:str}/stop", include_in_schema=False)
async def dispatch_stop(
    workflow: Annotated[str, PathParameter()], item_id: Annotated[str, PathParameter()]
) -> Response:
    """Send this item's run Ctrl-C. Its row follows the run."""
    try:
        stopped = await asyncio.to_thread(dispatch.stop, item_id, workflow)
    except dispatch_refusals.UnknownItem as refused:
        return _refusal(str(refused), 404)
    except dispatch_refusals.MachineOffline as refused:
        return _refusal(str(refused), 409)
    live.mark_fleet()
    return Response(content={"ok": stopped}, status_code=201)
