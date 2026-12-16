"""The size of a desktop app's window: the one the app opened it at, or the `Viewport` a step plays at."""

from __future__ import annotations

import time
from typing import Any, Callable

from ostler.book.desktopsession.session import Session
from ostler.book.errors import BookError
from ostler.book.nodedriver import NodeDriver
from ostler.book.screen import Viewport

SETTLES_S = 2.0


class Sizing(NodeDriver):
    """What `Desktop` does with the size of its window."""

    ask: Callable[..., dict[str, Any]]
    until: Callable[..., Any]
    opened_session: Callable[[], Session]
    opened_at: tuple[int, int] | None = None
    viewport: Viewport | None = None

    def resize(self, viewport: Viewport | None) -> None:
        """Gives the window the size of a `Viewport`, or the size the app opened it at for None, and waits until the app
        laid itself out at it."""
        if viewport is None and self.opened_at is None:
            return
        width, height = self.sized()
        self.opened_at = self.opened_at or (width, height)
        wanted = self.opened_at if viewport is None else (viewport.width, viewport.height)
        if viewport is not None:
            across, down = self.opened_session().size()
            if wanted[0] > across or wanted[1] > down:
                raise BookError(f"the viewport {viewport.name} is {wanted[0]}x{wanted[1]}, and the session's display is {across}x{down}")
        self.viewport = viewport
        if (width, height) != wanted:
            before = self.laid_out()
            self.ask("resize", width=wanted[0], height=wanted[1])
            self.until(lambda: self.sized() == wanted, f"the window never took the size {wanted[0]}x{wanted[1]}")
            self.relaid(before)

    def relaid(self, before: list[tuple[int, int, int, int]]) -> None:
        """Waits until the app's nodes have moved and two reads agree. An app that draws the same at both sizes moves none,
        so the wait ends after `SETTLES_S` without a fault."""
        give_up, last = time.monotonic() + SETTLES_S, before
        while time.monotonic() < give_up:
            now = self.laid_out()
            if now != before and now == last:
                return
            last = now
            time.sleep(0.05)

    def sized(self) -> tuple[int, int]:
        window = self.ask("window").get("window")
        if window is None:
            raise BookError("the app shows no window")
        return window[2], window[3]

    def laid_out(self) -> list[tuple[int, int, int, int]]:
        return [node.box for node in self.nodes()]
