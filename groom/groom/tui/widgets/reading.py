from __future__ import annotations

import time
from collections.abc import Callable

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.widgets import Button, Static

from groom.tui.activity import Line
from groom.tui.link import Frame, Link, LinkError
from groom.tui.reading import Reading, entry_reading, stub_reading, turn_reading
from groom.tui.subject import Subject
from groom.tui.widgets.lines import ENTRY_PAGE, EarlierEntries, build_entry, entry_keys, windowed
from groom.tui.widgets.reconcile import reconcile

READABLE = ("step:", "failed:", "gate:", "retry:", "churn:")


def unsettled(data: Frame, turn: bool, alive: bool) -> bool:
    if turn:
        return alive and data["head"]["status"] == "running"
    return data["head"].get("state") in ("open", "running") or not data.get("next") or not data.get("taken", True)


class ReadingPane(Vertical):
    can_focus = True
    DEFAULT_CSS = """
    ReadingPane { height: auto; margin-top: 1; border-top: solid $primary-darken-2; }
    ReadingPane:focus { border-top: solid $accent; }
    ReadingPane Static { height: auto; }
    ReadingPane #reading-entries { height: auto; }
    """
    BINDINGS = [
        Binding("j,down", "scroll_pane(2)", "Down", show=False),
        Binding("k,up", "scroll_pane(-2)", "Up", show=False),
    ]

    def __init__(self, link: Link) -> None:
        super().__init__(id="reading")
        self.link = link
        self.unsettled = False
        self._fresh: Callable[[float], Reading] | None = None
        self.key = ""
        self._reading: Reading | None = None
        self._alive = False
        self._limit = ENTRY_PAGE

    def compose(self) -> ComposeResult:
        yield Static(id="reading-head")
        yield Vertical(id="reading-entries")

    @property
    def next(self) -> str:
        return self._reading.next if self._reading is not None else ""

    def head(self, text: Text) -> None:
        self.query_one("#reading-head", Static).update(text)

    async def say(self, key: str, text: str) -> None:
        await self._clear(key)
        self.head(Text(text, style="dim"))

    async def _clear(self, key: str) -> None:
        self.key = key
        self._reading = None
        self._fresh = None
        self.unsettled = False
        self._limit = ENTRY_PAGE
        await self.query_one("#reading-entries", Vertical).remove_children()

    async def show(self, key: str, reading: Reading) -> None:
        if key != self.key:
            await self._clear(key)
        self._reading = reading
        self.head(reading.head)
        await self._draw(reading)

    async def _draw(self, reading: Reading) -> None:
        await reconcile(
            self.query_one("#reading-entries", Vertical), windowed(entry_keys(reading.entries), self._limit), build_entry
        )

    def tick(self) -> None:
        if self._fresh is not None:
            self.head(self._fresh(time.time()).head)

    def set_alive(self, alive: bool) -> None:
        if alive == self._alive:
            return
        self._alive = alive
        if not alive:
            self.unsettled = False
        if self._fresh is not None:
            self.head(self._fresh(time.time()).head)

    async def read(self, subject: Subject, key: str, turn: bool, line: Line | None) -> None:
        if not turn and not key.startswith(READABLE):
            if line is not None:
                await self.show(key, stub_reading(line))
            return
        if key != self.key:
            where = " from the archive" if turn and subject.archived else ""
            await self.say(key, f"Reading this {'turn' if turn else 'step'}{where}…")
        try:
            data = await self.link.get(subject.api("activity" if turn else "entry", key))
        except LinkError:
            if self._fresh is None:
                what = "This turn" if turn else "The details of this step"
                rest = "The rest of the run is still here." if turn else "The row in the timeline stays."
                await self.say(key, f"{what} could not be read.\n{rest} Press R to try again.")
            self.unsettled = True
            return

        self._alive = subject.alive

        def fresh(now: float) -> Reading:
            return turn_reading(data, self._alive, now) if turn else entry_reading(data, now)

        await self.show(key, fresh(time.time()))
        self._fresh = fresh
        self.unsettled = unsettled(data, turn, subject.alive)

    @on(Button.Pressed, ".entry-earlier")
    async def _earlier(self, event: Button.Pressed) -> None:
        event.stop()
        if isinstance(event.button, EarlierEntries) and self._reading is not None:
            self._limit += ENTRY_PAGE
            await self._draw(self._reading)

    def action_scroll_pane(self, lines: int) -> None:
        for parent in self.ancestors:
            if isinstance(parent, VerticalScroll):
                parent.scroll_relative(y=lines, animate=False)
                return
