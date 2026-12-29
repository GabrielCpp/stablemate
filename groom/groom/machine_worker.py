"""The worker: starts the runs groom sends to this machine and hands everything they write back to it."""

from __future__ import annotations

import asyncio
import base64
import itertools
import logging
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

from platformdirs import user_data_dir
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException
from workhorse import control
from workhorse.catalog import CatalogEntry

from groom import catalog
from groom.machine_frames import (
    FRAME_MAX,
    FROM_GROOM,
    Ack,
    Command,
    Control,
    Exited,
    FileChunk,
    Hello,
    ReadCatalog,
    Refused,
    Reply,
    Sent,
    Start,
    Stop,
    Telemetry,
    Verdict,
    Welcome,
)
from groom.machine_spool import Chunk, HeldRun, RunRecord, Spool
from groom.machine_telemetry import SIGNAL_OF, TelemetryEndpoint

logger = logging.getLogger(__name__)

POLL_S = 1.0
RETRY_S = 5.0
RECONNECT_MAX_S = 30.0


class WorkerRefused(Exception):
    """Groom turned this worker away, and trying again would not change its answer."""


class _LinkLost(Exception):
    """The connection to groom ended."""


def _workflows() -> list[CatalogEntry]:
    catalog.reset()
    return [
        entry.model_copy(update={"params": catalog.effective_params(entry)})
        for _, entry in sorted(catalog.load().items())
    ]


class Worker:
    """One machine's end of the link."""

    def __init__(self, name: str, url: str, token: str, root: Path) -> None:
        self._name = name
        self._url = url
        self._token = token
        self._spool = Spool(root)
        self._telemetry = TelemetryEndpoint(self._spool)
        self._starting = threading.Lock()
        self._entries: dict[str, CatalogEntry] = {}

    def close(self) -> None:
        self._telemetry.close()

    async def run(self) -> None:
        """Hold a connection to groom, and take a new one each time it is lost."""
        wait = 1.0
        while True:
            if not self._entries:
                await self.read_catalog()
            try:
                async with connect(self._url, max_size=FRAME_MAX, proxy=None) as socket:
                    await self._greet(socket)
                    logger.info("worker: %s is connected to groom", self._name)
                    wait = 1.0
                    await _Session(self, socket).serve()
            except* (OSError, TimeoutError, WebSocketException, _LinkLost) as lost:
                logger.warning("worker: no link to groom at %s, next try in %.0fs: %s", self._url, wait, _reason(lost))
            await asyncio.sleep(wait)
            wait = min(wait * 2, RECONNECT_MAX_S)

    async def _greet(self, socket: ClientConnection) -> None:
        hello = Hello(
            machine=self._name,
            token=self._token,
            workflows=list(self._entries.values()),
            runs=sorted(self._spool.held),
        )
        await socket.send(hello.model_dump_json())
        answer = FROM_GROOM.validate_json(await socket.recv())
        if isinstance(answer, Refused):
            raise WorkerRefused(answer.error)
        if not isinstance(answer, Welcome):
            raise _LinkLost(f"groom opened with {answer.type}")

    async def read_catalog(self) -> list[CatalogEntry]:
        entries = await asyncio.to_thread(_workflows)
        self._entries = {entry.workflow: entry for entry in entries}
        return entries

    def held(self) -> list[HeldRun]:
        return list(self._spool.held.values())

    def held_run(self, run_id: str) -> HeldRun | None:
        return self._spool.held.get(run_id)

    def forget(self, run: HeldRun) -> None:
        self._spool.forget(run)

    def start(self, asked: Start) -> tuple[HeldRun | None, str]:
        """Start the run, or say why this machine cannot. A repeat of the same attempt returns the run already started."""
        with self._starting:
            return self._start(asked)

    def _start(self, asked: Start) -> tuple[HeldRun | None, str]:
        known = self._spool.held.get(asked.run_id)
        if known is not None:
            if known.record.attempt == asked.attempt:
                return known, ""
            if not known.over():
                return None, f"run {asked.run_id} is still running on {self._name}"
            self._spool.forget(known)
        entry = self._entries.get(asked.workflow)
        if entry is None:
            return None, f"{asked.workflow} is not installed on {self._name}"
        if not Path(asked.launch_dir).is_dir():
            return None, f"no such directory on {self._name}: {asked.launch_dir}"
        record = RunRecord(asked.run_id, asked.workflow, asked.launch_dir, asked.attempt)
        try:
            run = self._spool.start(
                record, entry.command, entry.flow, asked.params, self._telemetry.url_for(asked.run_id)
            )
        except Exception as failed:
            logger.exception("worker: could not start %s", asked.run_id)
            return None, f"{self._name} could not start it: {failed}"
        return run, ""


def _reason(group: BaseExceptionGroup[BaseException]) -> str:
    first: BaseException = group
    while isinstance(first, BaseExceptionGroup):
        first = first.exceptions[0]
    return str(first) or type(first).__name__


class _Session:
    """One connection's work: follow each held run, and answer groom's commands."""

    def __init__(self, worker: Worker, socket: ClientConnection) -> None:
        self._worker = worker
        self._socket = socket
        self._numbers = itertools.count(1)
        self._waiting: dict[int, asyncio.Future[Verdict]] = {}
        self._followed: dict[str, HeldRun] = {}

    async def serve(self) -> None:
        async with asyncio.TaskGroup() as group:
            for run in self._worker.held():
                self._follow(group, run)
            async for raw in self._socket:
                message = FROM_GROOM.validate_json(raw)
                if isinstance(message, Ack):
                    waiting = self._waiting.pop(message.seq, None)
                    if waiting is not None and not waiting.done():
                        waiting.set_result(message.verdict)
                elif isinstance(message, Start | Stop | ReadCatalog | Control):
                    group.create_task(self._obey(group, message))
            raise _LinkLost("groom closed the connection")

    def _follow(self, group: asyncio.TaskGroup, run: HeldRun) -> None:
        if self._followed.get(run.record.run_id) is not run:
            self._followed[run.record.run_id] = run
            group.create_task(self._hand_over(run))

    async def _obey(self, group: asyncio.TaskGroup, command: Command) -> None:
        if isinstance(command, ReadCatalog):
            entries = await self._worker.read_catalog()
            await self._reply(Reply(id=command.id, ok=True, workflows=entries))
            return
        if isinstance(command, Start):
            run, error = await asyncio.to_thread(self._worker.start, command)
            pid = run.record.pid if run is not None else None
            await self._reply(Reply(id=command.id, ok=run is not None, error=error, pid=pid))
            if run is not None:
                self._follow(group, run)
            return
        run = self._worker.held_run(command.run_id)
        if run is None:
            await self._reply(Reply(id=command.id, ok=False, error=f"no such run: {command.run_id}"))
            return
        if isinstance(command, Control):
            await self._reply(await self._control(command, run))
            return
        await self._reply(Reply(id=command.id, ok=True))
        await asyncio.to_thread(run.interrupt)

    async def _control(self, command: Control, run: HeldRun) -> Reply:
        action = command.request.get("action")
        if not isinstance(action, str) or not action.strip():
            return Reply(id=command.id, ok=False, error="control request requires an action")
        req = control.Request.from_raw(command.request)
        if req is None:
            return Reply(id=command.id, ok=False, error="invalid control request")
        try:
            payload = await asyncio.to_thread(control.send, run.run_dir, req)
        except (OSError, control.ControlProtocolError, control.Unanswered) as exc:
            return Reply(id=command.id, ok=False, error=str(exc))
        return Reply(id=command.id, ok=True, payload=dict(payload))

    async def _reply(self, reply: Reply) -> None:
        await self._socket.send(reply.model_dump_json())

    async def _send(self, build: Callable[[int], Sent]) -> Verdict:
        """Send one message until groom has decided on it."""
        while True:
            message = build(next(self._numbers))
            answered: asyncio.Future[Verdict] = asyncio.get_running_loop().create_future()
            self._waiting[message.seq] = answered
            await self._socket.send(message.model_dump_json())
            verdict = await answered
            if verdict != "retry":
                return verdict
            await asyncio.sleep(RETRY_S)

    async def _hand_over(self, run: HeldRun) -> None:
        """Send the run's files, then the telemetry that was waiting before them, each second until the run ends and groom has all of it. A run groom no longer follows is only watched to its end."""
        followed = True
        while True:
            over = await asyncio.to_thread(run.over)
            if followed:
                exports = await asyncio.to_thread(run.telemetry)
                followed = await self._send_files(run) and await self._send_telemetry(run, exports)
                if not followed:
                    logger.warning("worker: groom no longer follows %s", run.record.run_id)
            if over:
                if followed:
                    await self._send_ending(run)
                await asyncio.to_thread(self._worker.forget, run)
                return
            await asyncio.sleep(POLL_S)

    async def _send_files(self, run: HeldRun) -> bool:
        for name, path in await asyncio.to_thread(run.changed):
            pieces = run.chunks(name, path)

            def take(pieces: Iterator[Chunk] = pieces) -> Chunk | None:
                return next(pieces, None)

            try:
                while (piece := await asyncio.to_thread(take)) is not None:
                    data = base64.b64encode(piece.data).decode()
                    verdict = await self._send(
                        lambda seq, piece=piece, data=data: FileChunk(
                            seq=seq,
                            run_id=run.record.run_id,
                            path=piece.path,
                            offset=piece.offset,
                            data=data,
                            last=piece.last,
                        )
                    )
                    if verdict == "gone":
                        return False
            except FileNotFoundError:
                continue
        return True

    async def _send_telemetry(self, run: HeldRun, exports: list[Path]) -> bool:
        for path in exports:
            data = base64.b64encode(await asyncio.to_thread(path.read_bytes)).decode()
            signal = SIGNAL_OF[path.suffix.removeprefix(".")]
            verdict = await self._send(
                lambda seq, signal=signal, data=data: Telemetry(
                    seq=seq,
                    run_id=run.record.run_id,
                    run_dir=str(run.run_dir),
                    signal=signal,
                    data=data,
                )
            )
            if verdict == "gone":
                return False
            path.unlink()
        return True

    async def _send_ending(self, run: HeldRun) -> None:
        code, ended_at = await asyncio.to_thread(run.ending)
        await self._send(
            lambda seq: Exited(seq=seq, run_id=run.record.run_id, exit_code=code, ended_at=ended_at)
        )


def run(name: str, url: str, token_file: str) -> None:
    """Serve this machine until it is stopped, or exit 1 with the reason groom refused it."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        token = Path(token_file).expanduser().read_text(encoding="utf-8").strip()
    except OSError as unreadable:
        print(f"error: cannot read the token file: {unreadable}", file=sys.stderr)
        raise SystemExit(1) from None
    worker = Worker(name, url, token, Path(user_data_dir("groom")) / "worker" / name)
    try:
        asyncio.run(worker.run())
    except WorkerRefused as refused:
        print(f"error: {refused}", file=sys.stderr)
        raise SystemExit(1) from None
    except KeyboardInterrupt:
        pass
    finally:
        worker.close()
