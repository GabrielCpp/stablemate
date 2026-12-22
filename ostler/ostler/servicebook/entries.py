"""What a journey does to the app behind an entry point: restart it, clear it, stop it and start it again."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ostler.servicebook import proving
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.stack import Part

if TYPE_CHECKING:
    from ostler.servicebook.play import Player


class Entries:
    def __init__(self, player: Player) -> None:
        self.player = player
        self.stopped: list[Part] = []

    def act(self, book: Book, step: proving.Restart) -> None:
        """Restarts the app behind the entry and keeps what it saved, or does what the step's own kind says."""
        named = next((each for each in book.service.entries if each.name == step.entry), None)
        if named is None:
            raise BookError(f"{book.module} has no entry point named {step.entry}")
        if isinstance(step, proving.Clear):
            if named.kind not in ("desktop", "page"):
                raise BookError(f"clear({step.entry!r}) names neither a page nor a desktop entry")
            self.player.pages.clear()
        elif isinstance(step, (proving.Stop, proving.Start)):
            if named.kind in ("desktop", "command"):
                raise BookError(f"stop and start name an entry a server answers, and {step.entry} is a {named.kind}")
            part = self.player.stack.behind(named.address)
            self._stop(part) if isinstance(step, proving.Stop) else self._start(part)
        elif named.kind == "desktop":
            self.player.pages.restart()
        else:
            self.player.stack.restart(self.player.stack.behind(named.address))
        self.player.unsettle()

    def _stop(self, part: Part) -> None:
        if part not in self.stopped:
            self.player.stack.stop(part)
            self.stopped.append(part)

    def _start(self, part: Part) -> None:
        if part not in self.stopped:
            raise BookError(f"start names {part.name}, which no step stopped")
        self.player.stack.start(part)
        self.stopped.remove(part)

    def start_all(self) -> None:
        """Starts again what the journey left stopped, so the next one finds the whole app."""
        for part in [*self.stopped]:
            self._start(part)
            self.player.unsettle()
