from __future__ import annotations

import asyncio
import time

from textual.app import ComposeResult
from textual.widgets import Static

from groom.tui import attend
from groom.tui import store as client
from groom.tui.checkout import Checkout
from groom.tui.history import ended_strip
from groom.tui.link import Frame, Link
from groom.tui.subject import Subject
from groom.tui.tabs import diff_count, tabs_for
from groom.tui.widgets.activity import ActivityTab
from groom.tui.widgets.checkout_tab import CheckoutTab
from groom.tui.widgets.diff import DiffTab
from groom.tui.widgets.files import FilesTab
from groom.tui.widgets.gate import GateBlock, GateStrip
from groom.tui.widgets.head import activity_text, head_text
from groom.tui.widgets.overview import OverviewTab
from groom.tui.widgets.run_pane import RunPane


class DetailPane(RunPane):
    def __init__(self, link: Link) -> None:
        super().__init__(link, "detail")
        self._lock = asyncio.Lock()
        self._run = ""
        self.checkout = Checkout()

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        yield Static(id="activity")
        yield Static(id="attendant")
        yield Static(id="ended-strip")
        yield Static(id="note")
        yield GateStrip()
        yield Static(id="tabs")
        yield OverviewTab(self.link)
        yield ActivityTab(self.link)
        yield DiffTab(self.link, self.checkout)
        yield FilesTab(self.link, self.checkout)

    @property
    def gates(self) -> GateStrip:
        return self.query_one(GateStrip)

    @property
    def diff_tab(self) -> DiffTab:
        return self.query_one(DiffTab)

    def pick_checkout(self) -> None:
        tab = self.open_run_tab
        if isinstance(tab, CheckoutTab) and tab.subject is not None:
            tab.when_read(tab.pick)

    def blocks(self) -> list[GateBlock]:
        return self.gates.blocks()

    def counts(self, subject: Subject) -> dict:
        return super().counts(subject) | diff_count(subject, self.diff_tab.totals)

    def _subject(self, store: client.Store) -> Subject | None:
        row = client.run_by_id(store, store.selected)
        detail = store.detail
        if row is None or detail is None or not detail.get("found", True):
            return None
        return Subject(store.selected, row, detail)

    def tick(self, store: client.Store) -> None:
        subject = self._subject(store)
        if subject is None or self._run != subject.key:
            return
        self.query_one("#head", Static).update(head_text(subject.row, subject.detail))
        self.gates.retitle()
        self._strip(subject.ended)
        self.subject = subject
        self.retab()
        tab = self.open_run_tab
        if tab is not None:
            tab.tick()

    def _strip(self, ended: Frame | None) -> None:
        self.query_one("#ended-strip", Static).update(ended_strip(ended, time.time()) if ended else "")

    def _blank(self) -> None:
        self.subject = None
        self.apply("")
        self._strip(None)

    async def show(self, store: client.Store) -> None:
        async with self._lock:
            await self._show(store)

    async def _forget(self, run: str) -> None:
        self._run = run
        self.checkout.chosen = ""
        self.checkout.names = []
        await self.forget_tabs()
        await self.gates.clear()

    async def _show(self, store: client.Store) -> None:
        head = self.query_one("#head", Static)
        note = self.query_one("#note", Static)
        row = client.run_by_id(store, store.selected)
        if store.selected != self._run:
            await self._forget(store.selected)
        if not store.selected or row is None:
            head.update("")
            self.query_one("#activity", Static).update("")
            self.query_one("#attendant", Static).update("")
            note.update("Select a run and press enter to read it.")
            self._blank()
            return
        head.update(head_text(row, store.detail))
        self.query_one("#activity", Static).update(activity_text(store.detail))
        self.query_one("#attendant", Static).update(attend.attendant_line(client.attendant_of(store, str(row.get("run_id") or ""))))
        subject = self._subject(store)
        if subject is None:
            note.update("Loading…" if store.detail is None else "Run not found.")
            self._blank()
            return
        note.update("")
        await self.gates.show(subject.key, subject.detail)
        self._strip(subject.ended)
        self.follow(subject, tabs_for(subject, bool(self.diff_tab.read_at)))
