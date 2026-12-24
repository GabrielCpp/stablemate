from __future__ import annotations

import time

from rich.console import Group, RenderableType
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.message import Message
from textual.widgets import OptionList, Static

from groom.tui import overview
from groom.tui.breakdown import (
    SORTS,
    breakdown_rows,
    heading_line,
    headings,
    item_note,
    median_note,
    next_view,
    offered_views,
    row_line,
    shown_view,
)
from groom.tui.link import Frame, Link, LinkError
from groom.tui.subject import Subject
from groom.tui.tiles import strip_table, tiles, tiles_table
from groom.tui.widgets.options import sync_options
from groom.tui.widgets.run_tab import RunTab
from groom.tui.widgets.selectable import SelectableOptionList, SelectableStatic

RETRY_S = 5.0
DEFAULT_WIDTH = 72


def choices(options: tuple[tuple[str, str], ...], active: str, key: str) -> Text:
    text = Text()
    for name, label in options:
        text.append(f"[{label}]" if name == active else f" {label} ", style="bold" if name == active else "dim")
    return text.append(f" ({key})", style="dim")


def _note(data: Frame, view: str) -> str:
    if view == "node":
        return median_note(data)
    return item_note(data) if view == "item" else ""


class OverviewTab(RunTab):
    kind = "overview"
    can_focus = True
    DEFAULT_CSS = """
    OverviewTab { height: auto; }
    OverviewTab Static { height: auto; }
    OverviewTab OptionList { height: auto; max-height: 16; border: none; padding: 0; }
    """
    BINDINGS = [
        Binding("v", "next_view", "Breakdown"),
        Binding("s", "next_sort", "Sort"),
        Binding("m", "open_moment", "Ending moment"),
    ]

    class Moment(Message):
        def __init__(self, key: str) -> None:
            super().__init__()
            self.key = key

    def __init__(self, link: Link) -> None:
        super().__init__(link)
        self.data: Frame | None = None
        self.view = "flow"
        self.sort = "time"
        self._flipped: frozenset[str] = frozenset()
        self._cache: dict[str, Text] = {}

    def compose(self) -> ComposeResult:
        yield SelectableStatic(id="overview-top")
        yield Static(id="overview-views")
        yield Static(id="overview-heading")
        yield SelectableOptionList(id="overview-breakdown")
        yield SelectableStatic(id="overview-rest")

    @property
    def problems(self) -> int:
        return int(((self.data or {}).get("standing") or {}).get("problems") or 0)

    def rev_of(self, subject: Subject) -> object:
        return (subject.run_id, subject.alive, (subject.ended or {}).get("ending"), subject.detail.get("figures_rev"))

    def focus_list(self) -> None:
        listing = self.query_one("#overview-breakdown", OptionList)
        (listing if listing.display else self).focus()

    async def clear_body(self) -> None:
        self.data = None
        self._flipped = frozenset()
        self._draw(None, None)

    async def load(self, subject: Subject, quiet: bool) -> None:
        if not subject.run_id:
            self._draw(overview.said(overview.NO_RUN_ID), None)
            return
        if not (quiet and self.data):
            self.data = None
            self._draw(Text(overview.reading_text(subject), style="dim"), None)
        try:
            data = await self.link.get(subject.api("overview"))
        except LinkError:
            if self.data is None:
                self._draw(overview.said(overview.failed_text(subject)), None)
            else:
                self.set_timer(RETRY_S, self._retry)
            return
        self.data = data
        self.render_data()
        if self.has_focus:
            self.focus_list()
        self.finish_read()

    def _retry(self) -> None:
        if self.subject is not None and self.data is not None:
            self.open(quiet=True)

    def _draw(self, top: RenderableType | None, rest: RenderableType | None) -> None:
        self.query_one("#overview-top", Static).update(top or "")
        self.query_one("#overview-rest", Static).update(rest or "")
        if rest is None:
            self._cache = sync_options(self.query_one("#overview-breakdown", OptionList), [], self._cache)
            for name in ("views", "heading", "breakdown"):
                self.query_one(f"#overview-{name}").display = False

    def render_data(self) -> None:
        if self.data is not None and self.subject is not None:
            self._draw_top(self.data, self.subject)
            self._draw_breakdown(self.data, self.subject)

    def _draw_top(self, data: Frame, subject: Subject) -> None:
        now = time.time()
        gone, finished = data.get("archive") == "gone", bool(data.get("finished"))
        running, strip = subject.detail.get("running"), subject.detail.get("strip")
        parts: list[RenderableType] = []
        banner = None if subject.alive else overview.ending_banner(data.get("ending"))
        if banner is not None:
            parts += [banner, ""]
        if strip and not gone:
            parts += [strip_table(strip, now), ""]
        if gone:
            parts += [overview.said(overview.GONE), ""]
        elif not finished:
            parts.append(overview.said(overview.NOTHING_YET, ""))
        if gone or finished:
            parts.append(tiles_table(tiles(data, running, subject.ended, now)))
        if finished and not gone:
            parts.append(overview.wall_clock(data["clock"]))
        self._draw(Group(*parts), overview.lower_half(data, subject))

    def _draw_breakdown(self, data: Frame, subject: Subject) -> None:
        listing = self.query_one("#overview-breakdown", OptionList)
        finished = bool(data.get("finished"))
        running = subject.detail.get("running")
        shown = data.get("archive") != "gone" and (finished or running is not None)
        for name in ("views", "heading", "breakdown"):
            self.query_one(f"#overview-{name}").display = shown
        if not shown:
            return
        view = shown_view(data, self.view) if finished else "flow"
        title = overview.section("Where the time and money went", _note(data, view))
        if finished:
            title.append("\n").append_text(choices(offered_views(data), view, "v"))
            if view != "item":
                title.append("   sort:").append_text(choices(SORTS, self.sort, "s"))
        width = (listing.size.width or DEFAULT_WIDTH) - 2
        self.query_one("#overview-views", Static).update(title)
        self.query_one("#overview-heading", Static).update(heading_line(headings(data, view, finished), width))
        rows = breakdown_rows(data, running, view, self.sort, self._flipped, finished, time.time())
        self._cache = sync_options(listing, [(row.key, row_line(row, width)) for row in rows], self._cache)

    def tick(self) -> None:
        self.render_data()

    def on_resize(self) -> None:
        self.render_data()

    @on(OptionList.OptionSelected, "#overview-breakdown")
    def _flip(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self._flipped ^= {str(event.option.id)}
        self.render_data()

    def action_next_view(self) -> None:
        if self.data is not None:
            self.view = next_view(self.data, shown_view(self.data, self.view))
            self.render_data()

    def action_next_sort(self) -> None:
        self.sort = "cost" if self.sort == "time" else "time"
        self.render_data()

    def action_open_moment(self) -> None:
        moment = ((self.data or {}).get("ending") or {}).get("moment")
        if moment:
            self.post_message(self.Moment(str(moment)))
