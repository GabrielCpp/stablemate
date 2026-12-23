"""The port workers connect to: lets registered machines in and keeps what their runs write."""

from __future__ import annotations

import asyncio
import base64
import logging
import sqlite3
from pathlib import Path

from pydantic import ValidationError
from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from groom import (
    dispatch,
    dispatch_ledger,
    live,
    machine_dispatch,
    machine_link,
    machine_mirror,
    machines,
    otlp,
    tasks,
    turns,
)
from groom.machine_frames import (
    FRAME_MAX,
    FROM_WORKER,
    PROTOCOL,
    Exited,
    FileChunk,
    Hello,
    Refused,
    Sent,
    Telemetry,
    Verdict,
    Welcome,
)
from groom.routes.telemetry import ingest_logs, ingest_metrics, ingest_traces

logger = logging.getLogger(__name__)

LOOPBACK = "127.0.0.1"
HELLO_S = 10.0

_SERVER: Server | None = None


class Intake:
    """Keeps what one machine's runs send."""

    def __init__(self, machine: str) -> None:
        self.machine = machine
        self._mirrors: dict[str, Path] = {}

    async def keep(self, message: Sent) -> Verdict:
        try:
            mirror = await self._mirror_of(message.run_id)
            if isinstance(mirror, str):
                return mirror
            if isinstance(message, FileChunk):
                return await asyncio.to_thread(self._keep_file, mirror, message)
            if isinstance(message, Telemetry):
                await self._keep_telemetry(mirror, message)
                return "ok"
            await self._keep_ending(mirror, message)
            return "ok"
        except (sqlite3.Error, OSError):
            logger.exception("machine %s: could not keep a %s of %s", self.machine, message.type, message.run_id)
            return "retry"

    async def _mirror_of(self, run_id: str) -> Path | Verdict:
        """The copy of a run this machine was given. ``retry`` while the run waits to be started again, ``gone`` for a run that is not this machine's."""
        known = self._mirrors.get(run_id)
        if known is not None:
            return known
        row = await asyncio.to_thread(dispatch_ledger.dispatch_get, run_id)
        if row is None or row["machine"] != self.machine:
            return "gone"
        if row["status"] == dispatch_ledger.DISPATCH_PENDING:
            return "retry"
        if row["status"] != dispatch_ledger.DISPATCH_RUNNING:
            return "gone"
        mirror = machine_mirror.mirror_dir(self.machine, str(row["queue"]), run_id)
        self._mirrors[run_id] = mirror
        return mirror

    def _keep_file(self, mirror: Path, chunk: FileChunk) -> Verdict:
        try:
            machine_mirror.write_chunk(
                mirror, chunk.path, chunk.offset, base64.b64decode(chunk.data), last=chunk.last
            )
        except (machine_mirror.PathRefused, FileExistsError, IsADirectoryError, NotADirectoryError):
            logger.warning("machine %s: no place for %s of %s", self.machine, chunk.path, chunk.run_id)
            return "skip"
        return "ok"

    async def _keep_telemetry(self, mirror: Path, sent: Telemetry) -> None:
        parse, ingest = {
            "traces": (otlp.parse_traces, ingest_traces),
            "metrics": (otlp.parse_metrics, ingest_metrics),
            "logs": (otlp.parse_logs, ingest_logs),
        }[sent.signal]
        try:
            records = parse(base64.b64decode(sent.data))
        except Exception:  # noqa: BLE001 - undecodable payload, whatever the cause: a resend would not mend it
            logger.warning("machine %s: unreadable %s of %s", self.machine, sent.signal, sent.run_id, exc_info=True)
            return
        for record in records:
            self._place(record, sent.run_dir, mirror)
        await ingest(records)

    def _place(self, record: dict, run_dir: str, mirror: Path) -> None:
        """Point a record at groom's copy of its run folder, and mark its checkout as one of that machine."""
        told = str(record.get("run_dir") or "")
        if told == run_dir or told.startswith(f"{run_dir}/"):
            record["run_dir"] = str(mirror) + told[len(run_dir) :]
        if record.get("workspace"):
            record["workspace"] = f"{self.machine}:{record['workspace']}"

    async def _keep_ending(self, mirror: Path, ending: Exited) -> None:
        await asyncio.to_thread(turns.harvest_run, mirror, ending.run_id, mirror.name.removesuffix(f"-{ending.run_id}"))
        await asyncio.to_thread(machine_dispatch.finish, ending.run_id, ending.exit_code, ending.ended_at)
        self._mirrors.pop(ending.run_id, None)
        tasks.spawn(asyncio.to_thread(dispatch.drain_all), name="dispatch-drain")


async def _admit(socket: ServerConnection) -> Hello | None:
    """The worker's hello when it may come in, else None after telling it why."""
    async with asyncio.timeout(HELLO_S):
        hello = FROM_WORKER.validate_json(await socket.recv())
    if not isinstance(hello, Hello):
        error = "the first message was not a hello"
    elif hello.protocol != PROTOCOL:
        error = f"groom speaks link version {PROTOCOL} and this worker {hello.protocol}; update the older one"
    elif not await asyncio.to_thread(machines.token_matches, hello.machine, hello.token):
        error = f"unknown machine or wrong token: {hello.machine}"
    else:
        return hello
    await socket.send(Refused(error=error).model_dump_json())
    return None


async def _serve_worker(socket: ServerConnection) -> None:
    try:
        hello = await _admit(socket)
    except (ValidationError, TimeoutError, ConnectionClosed):
        logger.warning("machine link: dropped a connection that sent no hello")
        return
    if hello is None:
        return
    name = hello.machine
    await machine_link.disconnect(name)
    await asyncio.to_thread(machines.keep_workflows, name, hello.workflows)
    await asyncio.to_thread(machine_dispatch.reconcile, name, set(hello.runs))
    link = machine_link.Link(name, socket)
    machine_link.join(link)
    logger.info("machine %s connected", name)
    try:
        await socket.send(Welcome().model_dump_json())
        await _note(name)
        tasks.spawn(asyncio.to_thread(dispatch.drain_all), name="dispatch-drain")
        await link.receive(Intake(name).keep)
    except ConnectionClosed:
        pass
    except ValidationError:
        logger.exception("machine %s sent an unreadable message", name)
    finally:
        machine_link.leave(link)
        await _note(name)
        logger.info("machine %s left", name)


async def _note(machine: str) -> None:
    await asyncio.to_thread(machines.seen, machine)
    live.bump("dispatch")


async def open_link(port: int) -> int:
    """Listen for workers on this computer only, and return the port. A machine elsewhere reaches it through ssh."""
    global _SERVER
    _SERVER = await serve(_serve_worker, LOOPBACK, port, max_size=FRAME_MAX)
    bound = int(next(iter(_SERVER.sockets)).getsockname()[1])
    logger.info("machine link on ws://%s:%d", LOOPBACK, bound)
    return bound


async def close_link() -> None:
    global _SERVER
    if _SERVER is not None:
        _SERVER.close()
        await _SERVER.wait_closed()
        _SERVER = None
