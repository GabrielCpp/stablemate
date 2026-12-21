from __future__ import annotations

import time

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Footer, Input, Static

from groom.tui import history
from groom.tui.clean import clean
from groom.tui.history import HistoryFilters, HistoryView
from groom.tui.link import Frame, Link, LinkError
from groom.tui.overview import said
from groom.tui.route import route
from groom.tui.screens.panel import Panel
from groom.tui.widgets.ended import EndedPane
from groom.tui.widgets.picker import Picker
from groom.tui.widgets.runfilter import RunFilter
from groom.tui.widgets.selectable import SelectableDataTable

HISTORY = "/api/history"
TITLES = {"workflow": "Workflow", "repo": "Repo", "ending": "Ending", "range": "Range"}


class HistoryScreen(Panel):
    DEFAULT_CSS = """
    HistoryScreen #history-scope, HistoryScreen #history-totals, HistoryScreen #history-note { height: auto; padding: 0 1; }
    HistoryScreen #history-totals { margin-bottom: 1; }
    HistoryScreen #history-left { width: 1fr; }
    HistoryScreen #history-left.narrow { width: 45%; border-right: solid $primary-darken-2; }
    HistoryScreen DataTable { height: 1fr; }
    """
    BINDINGS = [
        Binding("j", "step('down')", "Down", show=False),
        Binding("k", "step('up')", "Up", show=False),
        Binding("slash", "filter", "Filter"),
        Binding("w", "choose('workflow')", "Workflow"),
        Binding("p", "choose('repo')", "Repo"),
        Binding("e", "choose('ending')", "Ending"),
        Binding("u", "choose('range')", "Range"),
        Binding("c", "clear_filters", "Clear filters"),
        Binding("a", "show_older", "Older matches", show=False),
        Binding("o", "show_tab('overview')", "Overview"),
        Binding("t", "show_tab('activity')", "Activity"),
        Binding("x", "problems", "Problems"),
        Binding("R", "read_again", "Read again"),
    ]

    def __init__(self, link: Link, view: HistoryView, rev: int = 0, run_id: str = "") -> None:
        super().__init__()
        self.link = link
        self.view = view
        self.rev = rev
        self.wanted = run_id
        self.opened = ""
        self.runs: list[Frame] | None = None
        self.older: list[Frame] = []
        self.medians: Frame = {}
        self.endings: list[list[str]] = []
        self.failed = False
        self._columns: tuple[str, ...] = ()

    def compose(self) -> ComposeResult:
        yield RunFilter("Filter by run, repo, branch or label", "#history-table", self.view.filters.text)
        yield Static(id="history-scope")
        yield Static(id="history-totals")
        with Horizontal():
            with Vertical(id="history-left"):
                yield SelectableDataTable(id="history-table", cursor_type="row")
                yield Static(id="history-note")
            yield EndedPane(self.link)
        yield Footer()

    @property
    def table(self) -> DataTable[Text]:
        return self.query_one("#history-table", DataTable)

    @property
    def pane(self) -> EndedPane:
        return self.query_one(EndedPane)

    def on_mount(self) -> None:
        self.view.seen = time.time()
        self.table.focus()
        self._draw()
        self._reload()

    def on_unmount(self) -> None:
        self.view.seen = time.time()

    def rev_changed(self, rev: int) -> None:
        if rev != self.rev:
            self.rev = rev
            self._reload()

    def _reload(self) -> None:
        self.run_worker(self._fetch(), group="history", exclusive=True, exit_on_error=False)

    async def _fetch(self) -> None:
        try:
            body = await self.link.get(f"{HISTORY}?archives=1" if self.view.filters.archives else HISTORY)
        except LinkError:
            self.failed = self.runs is None
        else:
            self.failed = False
            self.runs = list(body.get("runs") or [])
            self.older = list(body.get("older") or [])
            self.medians = body.get("medians") or {}
            self.endings = list(body.get("endings") or [])
        beyond = next((run for run in self.older if str(run["run_id"]) == self.wanted), None)
        if beyond is not None:
            self._filter(history.filters_holding(beyond, self.view.filters, time.time()))
            return
        wanted = self._run(self.wanted)
        if wanted is not None:
            self.wanted = ""
            self._filter(history.filters_holding(wanted, self.view.filters, time.time()))
            await self.open_run(wanted)
            return
        self._draw()
        run = self._run(self.opened)
        if run is not None:
            await self.pane.show(run)

    def find(self, run_id: str) -> None:
        self.wanted = run_id
        self._reload()

    def _run(self, run_id: str) -> Frame | None:
        return next((run for run in self.runs or [] if str(run["run_id"]) == run_id), None)

    def _highlighted(self) -> str:
        table = self.table
        if not table.row_count or not table.is_valid_row_index(table.cursor_row):
            return ""
        return str(table.ordered_rows[table.cursor_row].key.value)

    def _note(self, shown: list[Frame]) -> Text:
        if self.failed:
            return said(history.FAILED)
        if self.runs is None:
            return Text(history.LOADING, style="dim")
        older = history.older_text(self._out_of_range())
        if shown or older:
            return Text(older, style="bold")
        return Text(history.NO_MATCH if self.runs else history.NONE_ENDED)

    def _out_of_range(self) -> int:
        return history.matches_out_of_range(self.runs or [], self.older, self.view.filters, time.time())

    def _draw(self) -> None:
        shown = history.shown_runs(self.runs or [], self.view.filters, time.time())
        self.query_one("#history-scope", Static).update(history.scope_text(self.view.filters, self.endings))
        totals = history.totals_text(shown, self.view.filters, self.medians) if self.runs is not None else Text()
        self.query_one("#history-totals", Static).update(totals)
        self.query_one("#history-note", Static).update(self._note(shown))
        self.pane.display = bool(self.opened)
        self.query_one("#history-left").set_class(bool(self.opened), "narrow")
        self._draw_table(shown)

    def _draw_table(self, shown: list[Frame]) -> None:
        table, at = self.table, self.opened or self._highlighted()
        columns = history.columns_for(shown, self.view.filters, bool(self.opened))
        table.clear(columns=columns != self._columns)
        if columns != self._columns:
            self._columns = columns
            for name in columns:
                table.add_column(name, key=name)
        for run in shown:
            table.add_row(*history.run_cells(run, columns, history.matched(run, self.view.filters)), key=str(run["run_id"]))
        table.display = bool(shown)
        row = next((index for index, run in enumerate(shown) if str(run["run_id"]) == at), 0)
        table.move_cursor(row=row, animate=False)

    def _filter(self, filters: HistoryFilters) -> None:
        before, self.view.filters = self.view.filters, filters
        box = self.query_one(RunFilter)
        if box.value != filters.text:
            with self.prevent(Input.Changed):
                box.value = filters.text
        self._draw()
        if before.archives != filters.archives:
            self._reload()

    async def open_run(self, run: Frame) -> None:
        self.opened = str(run["run_id"])
        self._draw()
        await self.pane.show(run)

    @on(DataTable.RowSelected, "#history-table")
    async def _selected(self, event: DataTable.RowSelected) -> None:
        run = self._run(str(event.row_key.value))
        if run is not None:
            await self.open_run(run)

    @on(Input.Changed, "#filter")
    def _typed(self, event: Input.Changed) -> None:
        self._filter(history.choose(self.view.filters, "text", event.value))

    @on(Input.Submitted, "#filter")
    def _left_filter(self) -> None:
        self.table.focus()

    def action_step(self, way: str) -> None:
        table = self.table
        table.action_cursor_down() if way == "down" else table.action_cursor_up()

    def action_filter(self) -> None:
        self.query_one(RunFilter).reveal()

    def action_choose(self, name: str) -> None:
        offered = history.choices(self.runs or [], self.endings, name)

        def decided(value: str | None) -> None:
            if value is not None:
                self._filter(history.choose(self.view.filters, name, value))

        self.app.push_screen(Picker(TITLES[name], offered, history.chosen(self.view.filters, name)), decided)

    def action_clear_filters(self) -> None:
        self._filter(HistoryFilters())

    def action_show_older(self) -> None:
        if self._out_of_range():
            self._filter(history.choose(self.view.filters, "range", str(history.EVERYTHING)))

    def action_show_tab(self, tab: str) -> None:
        if self.opened:
            self.pane.show_tab(tab)

    def action_problems(self) -> None:
        if self.opened:
            self.pane.toggle_problems()

    def action_read_again(self) -> None:
        run = self._run(self._highlighted())
        if run is not None and run.get("unreadable"):
            self.run_worker(self._retry(str(run["run_id"])), exit_on_error=False)
        elif self.opened:
            self.pane.read_again()
        else:
            self._reload()

    async def _retry(self, run_id: str) -> None:
        try:
            await self.link.post(route(HISTORY, run_id) + "/retry")
        except LinkError as exc:
            self.notify(f"groom did not answer the retry: {clean(exc)}", title="groom", severity="error", markup=False)
        self._reload()

    def action_back(self) -> None:
        if self.opened and self.focused is not None and self.pane in self.focused.ancestors_with_self:
            self.table.focus()
        elif self.opened:
            self.opened = ""
            self._draw()
            self.call_later(self.pane.forget_tabs)
        else:
            self.app.pop_screen()
