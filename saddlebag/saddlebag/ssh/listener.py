"""The SSH socket: one owner, and a thread of its own that hands each message to the agent."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import socket
import sys
import threading
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from saddlebag.protocol import Request
from saddlebag.ssh.agent import Agent
from saddlebag.ssh.client import Stranger, ask
from saddlebag.ssh.wire import string

logger = logging.getLogger(__name__)

MESSAGE_LIMIT = 256 * 1024
WORKERS = 16


class SocketTaken(OSError):
    """Something already answers at the address. The message names it and how to stop it."""


def _taken(where: str) -> SocketTaken:
    try:
        reply = ask(Request("status"), where)
    except Stranger as exc:
        return SocketTaken(str(exc))
    if reply is None:
        return SocketTaken(f"another program holds {where}, and answers nothing there")
    store, pid = reply.result.get("store"), reply.result.get("pid")
    stop = f"taskkill /F /PID {pid}" if sys.platform == "win32" else f"kill {pid}"
    return SocketTaken(f"a saddlebag serve over the {store} already answers on {where}. Stop it with: {stop}")


def _answers(where: str) -> bool:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
        try:
            probe.connect(where)
        except (FileNotFoundError, ConnectionRefusedError):
            return False
        return True


@contextlib.contextmanager
def _owned(where: str) -> Generator[None]:
    """Hold the address for one process. The lock ends with the process, so a leftover socket file is known as one."""
    if sys.platform == "win32":
        yield
        return
    import fcntl

    folder = Path(where).parent
    folder.mkdir(parents=True, exist_ok=True)
    folder.parent.chmod(0o700)
    folder.chmod(0o755)
    descriptor = os.open(folder / "agent.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise _taken(where) from exc
        if _answers(where):
            raise _taken(where)
        Path(where).unlink(missing_ok=True)
        try:
            yield
        finally:
            Path(where).unlink(missing_ok=True)
    finally:
        os.close(descriptor)


class _Loop:
    """The event loop of one listener, and what the starting thread learns of it."""

    def __init__(self, agent: Agent, where: str) -> None:
        self._agent = agent
        self._where = where
        self._workers = ThreadPoolExecutor(WORKERS, thread_name_prefix="ssh")
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop: asyncio.Event | None = None
        self.settled = threading.Event()
        self.failure: OSError | None = None

    def run(self) -> None:
        try:
            asyncio.run(self._serve())
        except OSError as exc:
            self.failure = exc
        finally:
            self.settled.set()
            self._workers.shutdown(wait=False, cancel_futures=True)

    def stop(self) -> None:
        if self._loop is not None and self._stop is not None:
            with contextlib.suppress(RuntimeError):
                self._loop.call_soon_threadsafe(self._stop.set)

    async def _serve(self) -> None:
        self._stop = asyncio.Event()
        self._loop = asyncio.get_running_loop()
        servers = await self._open(self._loop)
        self.settled.set()
        try:
            await self._stop.wait()
        finally:
            for server in servers:
                server.close()

    async def _open(self, loop: Any) -> list[Any]:
        def connection() -> asyncio.StreamReaderProtocol:
            return asyncio.StreamReaderProtocol(asyncio.StreamReader(loop=loop), self._talk, loop=loop)

        if sys.platform == "win32":
            return list(await loop.start_serving_pipe(connection, self._where.replace("/", "\\")))
        server = await loop.create_unix_server(connection, self._where)
        os.chmod(self._where, 0o666)
        return [server]

    async def _talk(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        loop = asyncio.get_running_loop()
        try:
            while True:
                size = int.from_bytes(await reader.readexactly(4), "big")
                if not 0 < size <= MESSAGE_LIMIT:
                    return
                message = await reader.readexactly(size)
                writer.write(string(await loop.run_in_executor(self._workers, self._agent.answer, message)))
                await writer.drain()
        except (asyncio.IncompleteReadError, OSError):
            return
        finally:
            writer.close()


@contextlib.contextmanager
def listening(agent: Agent, where: str) -> Generator[None]:
    """Answer SSH at ``where`` until the block ends, or raise SocketTaken before it begins."""
    with _owned(where):
        loop = _Loop(agent, where)
        thread = threading.Thread(target=loop.run, name="ssh-socket")
        thread.start()
        try:
            loop.settled.wait()
            if isinstance(loop.failure, PermissionError) and sys.platform == "win32":
                raise _taken(where) from loop.failure
            if loop.failure is not None:
                raise loop.failure
            yield
        finally:
            loop.stop()
            thread.join()
            agent.close()
