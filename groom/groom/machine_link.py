"""The connected machines, and the commands groom sends them."""

from __future__ import annotations

import asyncio
import itertools
from collections.abc import Awaitable, Callable

from websockets.asyncio.server import ServerConnection
from websockets.exceptions import ConnectionClosed

from groom import machines
from groom.dispatch_refusals import MachineOffline
from groom.machine_frames import FROM_WORKER, Ack, Command, Hello, ReadCatalog, Reply, Sent, Verdict

REPLY_S = 20.0

_LINKS: dict[str, Link] = {}


class Link:
    """One connected machine."""

    def __init__(self, machine: str, socket: ServerConnection) -> None:
        self.machine = machine
        self._socket = socket
        self._loop = asyncio.get_running_loop()
        self._numbers = itertools.count(1)
        self._waiting: dict[int, asyncio.Future[Reply]] = {}

    async def close(self) -> None:
        await self._socket.close()

    def lost(self) -> None:
        """Tell every command still waiting that no answer will come."""
        for waiting in self._waiting.values():
            if not waiting.done():
                waiting.set_exception(MachineOffline(self.machine))
        self._waiting.clear()

    async def ask(self, command: Command) -> Reply:
        """Send one command and return the worker's answer. A worker that gives none in time loses its connection, so it connects again and says what it holds."""
        number = next(self._numbers)
        answered: asyncio.Future[Reply] = self._loop.create_future()
        self._waiting[number] = answered
        try:
            await self._socket.send(command.model_copy(update={"id": number}).model_dump_json())
            async with asyncio.timeout(REPLY_S):
                return await answered
        except (TimeoutError, ConnectionClosed) as silent:
            await self.close()
            raise MachineOffline(self.machine) from silent
        finally:
            self._waiting.pop(number, None)

    def ask_from_thread(self, command: Command) -> Reply:
        return asyncio.run_coroutine_threadsafe(self.ask(command), self._loop).result()

    async def receive(self, keep: Callable[[Sent], Awaitable[Verdict]]) -> None:
        """Take what the worker sends until it leaves, and answer each message with what became of it."""
        async for raw in self._socket:
            message = FROM_WORKER.validate_json(raw)
            if isinstance(message, Reply):
                waiting = self._waiting.get(message.id)
                if waiting is not None and not waiting.done():
                    waiting.set_result(message)
            elif not isinstance(message, Hello):
                verdict = await keep(message)
                await self._socket.send(Ack(seq=message.seq, verdict=verdict).model_dump_json())


def join(link: Link) -> None:
    _LINKS[link.machine] = link


def leave(link: Link) -> None:
    """Take a closed connection out, unless a newer one of the same machine took its place."""
    link.lost()
    if _LINKS.get(link.machine) is link:
        del _LINKS[link.machine]


def connected() -> set[str]:
    """The machines on the line now."""
    return set(_LINKS)


def ask(machine: str, command: Command) -> Reply:
    """Send one command to a machine from a worker thread. Raises MachineOffline when it is not there to answer."""
    link = _LINKS.get(machine)
    if link is None:
        raise MachineOffline(machine)
    return link.ask_from_thread(command)


async def disconnect(machine: str) -> None:
    link = _LINKS.get(machine)
    if link is not None:
        await link.close()


def refresh_workflows() -> None:
    """Ask every connected machine what it can run now."""
    for machine in sorted(connected()):
        try:
            reply = ask(machine, ReadCatalog(id=0))
        except MachineOffline:
            continue
        machines.keep_workflows(machine, reply.workflows)
