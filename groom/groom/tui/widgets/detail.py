from __future__ import annotations

import asyncio

from textual import on
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Static

from groom.tui import attend
from groom.tui import store as client
from groom.tui.checkout import Checkout
from groom.tui.link import Link
from groom.tui.subject import Subject
from groom.tui.tabs import diff_count, problem_count, tabs_for, tabs_text
from groom.tui.widgets.activity import ActivityTab
from groom.tui.widgets.checkout_tab import CheckoutTab
from groom.tui.widgets.diff import DiffTab
from groom.tui.widgets.files import FilesTab
from groom.tui.widgets.gate import GateBlock, GateStrip
from groom.tui.widgets.head import activity_text, head_text
from groom.tui.widgets.overview import OverviewTab
from groom.tui.widgets.run_tab import RunTab


class DetailPane(VerticalScroll):
    def __init__(self, link: Link) -> None:
        super().__init__(id="detail")
        self._lock = asyncio.Lock()
        self._run = ""
        self._offered: tuple[str, ...] = ()
        self.link = link
        self.checkout = Checkout()
        self.tab = ""

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        yield Static(id="activity")
        yield Static(id="attendant")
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
    def activity_tab(self) -> ActivityTab:
        return self.query_one(ActivityTab)

    @property
    def diff_tab(self) -> DiffTab:
        return self.query_one(DiffTab)

    @property
    def run_tabs(self) -> dict[str, RunTab]:
        return {tab.kind: tab for tab in self.query(RunTab)}

    @property
    def open_run_tab(self) -> RunTab | None:
        return self.run_tabs.get(self.tab)

    def summary_changed(self, run_id: str) -> None:
        tab = self.query_one(OverviewTab)
        if tab.subject is not None and tab.subject.run_id == run_id:
            tab.open(quiet=True)

    def read_again(self) -> None:
        tab = self.open_run_tab
        if tab is not None:
            tab.open(quiet=True)

    def focus_tab(self) -> None:
        tab = self.open_run_tab
        if tab is not None:
            tab.focus_list()

    def pick_checkout(self) -> None:
        tab = self.open_run_tab
        if isinstance(tab, CheckoutTab) and tab.subject is not None:
            tab.pick()

    def blocks(self) -> list[GateBlock]:
        return self.gates.blocks()

    def _apply(self, tab: str) -> None:
        for name, held in self.run_tabs.items():
            held.display = tab == name
        if not tab:
            self.query_one("#tabs", Static).update("")

    def _problems(self) -> int:
        timeline = self.activity_tab.timeline
        return timeline.problems if timeline is not None else self.query_one(OverviewTab).problems

    def _retab(self, subject: Subject) -> None:
        counts = problem_count(self._problems()) | diff_count(subject, self.diff_tab.totals)
        self.query_one("#tabs", Static).update(tabs_text(self.tab, self._offered, counts))

    @on(RunTab.Loaded)
    def _loaded(self) -> None:
        tab = self.open_run_tab
        if tab is not None and tab.subject is not None:
            self._retab(tab.subject)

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
        self._retab(subject)
        tab = self.open_run_tab
        if tab is not None:
            tab.tick()

    async def show(self, store: client.Store) -> None:
        async with self._lock:
            await self._show(store)

    async def _forget(self, run: str) -> None:
        self._run = run
        self.tab = ""
        self.checkout.chosen = ""
        self.checkout.names = []
        self._apply("")
        for tab in self.run_tabs.values():
            await tab.forget()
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
            self._apply("")
            return
        head.update(head_text(row, store.detail))
        self.query_one("#activity", Static).update(activity_text(store.detail))
        self.query_one("#attendant", Static).update(attend.attendant_line(client.attendant_of(store, str(row.get("run_id") or ""))))
        subject = self._subject(store)
        if subject is None:
            note.update("Loading…" if store.detail is None else "Run not found.")
            self._apply("")
            return
        note.update("")
        await self.gates.show(subject.key, subject.detail)
        self._offered = tabs_for(subject, bool(self.diff_tab.read_at))
        if self.tab not in self._offered:
            self.tab = "overview"
        self._apply(self.tab)
        self._retab(subject)
        tab = self.open_run_tab
        if tab is not None:
            tab.follow(subject)
            tab.tick()
