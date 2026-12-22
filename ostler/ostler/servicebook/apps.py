"""Plays a book's screens in an app that holds the whole screen: a desktop app's window, or an app on a phone. One app is
open at a time, it has no address, and what it shows says which screen it is on."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator, Mapping
from typing import Any

from ostler.book.labels import as_label
from ostler.book.roles import ROLES
from ostler.book.screen import Component
from ostler.servicebook import signing, words
from ostler.servicebook.acting import PICKED, TYPED
from ostler.servicebook.asking import layered
from ostler.servicebook.clipboard import OfDesktop
from ostler.servicebook.framing import named
from ostler.servicebook.judging import Account
from ostler.servicebook.keys import Paste, Press
from ostler.servicebook.layout import InWindow
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.pages import TOLD_ROLES, Open, Pages
from ostler.servicebook.play import Player
from ostler.servicebook.seen import acts, part_shown, parts_of
from ostler.servicebook.states import Shows
from ostler.servicebook.values import View
from ostler.servicebook.waiting import patiently

BUILD_SECONDS = 1800
KIND_OF = {role: kind for kind, role in reversed(ROLES.items())}


def component(part: words.Part, announced: str = "") -> Component:
    return Component(None, KIND_OF.get(part.role, part.role), as_label(part.called), announced=announced)


def built(name: str, command: list[str]) -> None:
    """Builds a desktop app to its end, so the wait for its window counts only the app's own start."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=BUILD_SECONDS, check=False)
    except subprocess.TimeoutExpired as late:
        raise BookError(f"{name} did not build within {BUILD_SECONDS} seconds") from late
    if done.returncode:
        raise BookError(f"{name} did not build, exit {done.returncode}:\n{(done.stderr or done.stdout).strip()[-2000:]}")


class Apps(Pages):
    told_roles, places = TOLD_ROLES | {"text", "checkbox"}, InWindow()

    def __init__(self, player: Player, book: Book, app: words.Entry) -> None:
        super().__init__(player)
        self.clipboard = OfDesktop()
        self.book, self.app = book, app
        self.parts = [part for kind in (words.Frame, words.Screen) for of in book.of(kind) for part in of.parts().values()]

    @staticmethod
    def tries(window: Any, seconds: float) -> Iterator[None]:
        return patiently(seconds)

    def window(self, account: Account | None) -> Open:
        if 0 not in self.open_for:
            self.open_for[0] = Open(None, self._started())
        return self.open_for[0]

    def _started(self) -> Any:
        """The driver of the app, which the stack says how to launch."""
        raise NotImplementedError

    def launched(self, needed: str) -> dict[str, Any]:
        """What the stack gives to launch the app with, once the app is built."""
        stack = self.player.stack
        told = stack.launch(stack.behind(self.app.address).name)
        if not told.get(needed):
            raise BookError(f"{stack.file}: {self.app.address} gives no {needed} to launch")
        if told.get("build"):
            built(str(self.app.address), [str(each) for each in told["build"]])
        return told

    def clear(self) -> None:
        self.window(None).page.clear()

    def stranger(self, of: type[words.Screen], sends: Mapping[str, Any] | None = None) -> View:
        window = self.window(None)
        self.go(window, of, sends)
        self.fit(window, of.viewport)
        return signing.stranger(self, window, of)

    def at(self, window: Open, of: type[words.Screen]) -> bool:
        """Whether the app shows every part of one of the screen's cases."""
        seen = [each for item in self.snapshot(window) for each in item.all()]
        cases = [[part for part in of.parts().values() if part.when is None and not part.lists]]
        if layered(of):
            reader = self.player.judge.outcomes.reader
            rows, _ = reader.rows(of, frozenset(reader.groups(of)))
            cases = [parts_of(row.out[0], of) for row in rows if isinstance(row.out[0], Shows)]
        return any(due and all(any(part_shown(part, each) for each in seen) for part in due) for due in cases)

    def where(self, window: Open) -> str:
        return self._told(self.glance(window))

    def stands_at(self, window: Open, of: type[words.Screen]) -> None:
        """A window has no address, so what it shows says which screen it is."""

    def touch(self, window: Open, of: type[words.Interaction], sends: Mapping[str, Any]) -> None:
        self.fit(window, of.viewport)
        for each in acts(of):
            if isinstance(each, (Press, Paste)):
                self.press(window, of, each, sends)
                continue
            part = named(each, sends.get("email"), sends)
            if part.role in TYPED or part.role == PICKED and part.name in sends:
                window.page.fill(component(part), str(sends[part.name]))
            else:
                window.page.press(component(part))

    def press(self, window: Open, of: type[words.Interaction], each: Press | Paste, sends: Mapping[str, Any]) -> None:
        """Presses the keys, or pastes, the way the app's own system does."""
        raise NotImplementedError
