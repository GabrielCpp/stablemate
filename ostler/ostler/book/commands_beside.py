"""One service reached over HTTP and through a program it ships: a step that is
a command runs in the sandbox, every other step is sent as a request, and both
read one set of learned ids, so a record made by one is known to the other."""

from __future__ import annotations

from typing import Any

from ostler.book.command import Command, CommandSurface, Files, Outside
from ostler.book.http import Client, Endpoint, Reply, Witness
from ostler.book.httpsurface import HttpSurface
from ostler.book.outcome import Done, Outcome


class CommandsBeside(HttpSurface):
    """Subclass in place of `HttpSurface` when the service also ships a
    program, and hand it the `CommandSurface` that runs the program."""

    def __init__(self, client: Client, commands: CommandSurface):
        super().__init__(client)
        self.commands = commands
        commands.command_client.ids = client.ids

    def stop(self) -> None:
        self.commands.stop()

    def reset(self) -> None:
        super().reset()
        self.commands.restore()

    def witnesses(self) -> list[Witness]:
        return [*super().witnesses(), *self.commands.witnesses()]

    def send(self, call: Endpoint) -> Reply:
        if not isinstance(call, (Command, Files)):
            return super().send(call)
        self.commands.cover(self.covering)
        return self.commands.send(call)

    def perform(self, step: Any) -> Outcome:
        if not isinstance(step, Outside):
            return super().perform(step)
        self.commands.perform(step)
        return Done(self.rows(), ())

    def express(self, request: Any, outcome: Done) -> tuple[object, ...]:
        owner = self.commands if isinstance(request, Outside) else super()
        return owner.express(request, outcome)
