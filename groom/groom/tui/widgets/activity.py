from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.timer import Timer
from textual.widgets import Input, OptionList, Static

from groom.tui import activity_words as words
from groom.tui.activity import Filters, Timeline, next_problem, read_timeline
from groom.tui.activity_rows import bar_text, follow_text
from groom.tui.clean import clean
from groom.tui.link import Link, LinkError
from groom.tui.subject import Subject
from groom.tui.widgets.picker import Picker
from groom.tui.widgets.raw import RawView
from groom.tui.widgets.reading import ReadingPane
from groom.tui.widgets.run_tab import RunTab
from groom.tui.widgets.search import ActivitySearch
from groom.tui.widgets.timeline import TimelineList

ITEMS_PAGE = 20
READ_AFTER_S = 0.12
SEARCH_AFTER_S = 0.25
RETRY_S = 5.0
HEADINGS = ("item", "pass", "fold")
GONE_STATUS = 410


class ActivityTab(RunTab):
    kind = "activity"
    can_focus = True
    DEFAULT_CSS = """
    ActivityTab { height: auto; }
    ActivityTab Static { height: auto; }
    ActivityTab #activity-search { height: 3; }
    """
    BINDINGS = [
        Binding("j", "step(1)", "Down", show=False),
        Binding("k", "step(-1)", "Up", show=False),
        Binding("e", "next_problem", "Next problem"),
        Binding("slash", "search", "Search"),
        Binding("i", "pick_item", "Work item"),
        Binding("s", "toggle_steps", "Steps"),
        Binding("l", "toggle_logs", "Logs"),
        Binding("w", "toggle_raw", "Raw records"),
        Binding("n", "open_next", "What came next", show=False),
        Binding("c", "clear_filters", "Clear filters"),
        Binding("G", "back_to_live", "Back to live"),
    ]

    def __init__(self, link: Link) -> None:
        super().__init__(link)
        self.filters = Filters()
        self.raw = False
        self._reset()

    def _reset(self) -> None:
        self.timeline: Timeline | None = None
        self.filters = replace(self.filters, query="", item="", problems=False)
        self.selected = ""
        self._hits: dict[str, str] = {}
        self._search = ""
        self._note = ""
        self._busy = False
        self._folds: dict[str, bool] = {}
        self._found = ""
        self._skip: int | None = None
        self._aim = ""
        self._waits: dict[str, Timer] = {}

    def compose(self) -> ComposeResult:
        yield Static(id="activity-bar")
        yield ActivitySearch()
        yield Static(id="activity-note")
        yield TimelineList()
        yield ReadingPane(self.link)
        yield RawView(self.link)

    @property
    def listing(self) -> TimelineList:
        return self.query_one(TimelineList)

    @property
    def reading(self) -> ReadingPane:
        return self.query_one(ReadingPane)

    @property
    def raw_view(self) -> RawView:
        return self.query_one(RawView)

    def rev_of(self, subject: Subject) -> object:
        rev = (subject.run_id, subject.detail.get("figures_rev"), subject.detail.get("activity_rev"))
        return (*rev, subject.detail.get("metrics_rev")) if self.raw else rev

    def focus_list(self) -> None:
        listing = self.raw_view.listing if self.raw else self.listing
        (listing if listing.display else self).focus()

    async def clear_body(self) -> None:
        for timer in self._waits.values():
            timer.stop()
        self.app.workers.cancel_group(self, "reading")
        self.app.workers.cancel_group(self, "older")
        self._reset()
        self.raw_view.clear()
        self.query_one(ActivitySearch).hide()
        self.listing.clear_rows()
        self._say("")
        await self.reading.say("", "")

    def _say(self, text: str) -> None:
        self.query_one("#activity-note", Static).update(Text(text))
        self.query_one("#activity-bar", Static).update("")
        for widget in (self.listing, self.reading, self.raw_view):
            widget.display = False

    def _later(self, name: str, after: float, act: Callable[[], object]) -> None:
        if name in self._waits:
            self._waits[name].stop()
        self._waits[name] = self.set_timer(after, act)

    async def load(self, subject: Subject, quiet: bool) -> None:
        if not subject.run_id:
            self._say(words.NO_RUN_ID)
            return
        if not quiet or self.timeline is None:
            self._say(words.READING)
        if self.raw:
            await self.raw_view.load(subject, quiet)
        asked = self.filters
        await self._read_timeline(subject, asked)
        if self.has_focus:
            self.focus_list()
        if self.timeline is not None and asked.needle and asked == self.filters:
            await self._search_run(subject, asked.needle)

    async def _read_timeline(self, subject: Subject, asked: Filters) -> bool:
        window = {"items": str(ITEMS_PAGE)} if self._skip is None else {"skip": str(self._skip)}
        query = ({} if asked.whole else window) | ({"logs": "1"} if asked.logs else {})
        try:
            body = await self.link.get(subject.api("activity", **query))
        except LinkError as exc:
            if self.timeline is None:
                self._say(words.GONE if exc.status == GONE_STATUS else words.FAILED)
            else:
                self._later("retry", RETRY_S, self._reread)
            return False
        self.listing.catch_up()
        first = self.timeline is None
        self.timeline = read_timeline(body, subject.alive)
        if not asked.whole:
            self._skip = self.timeline.older
        if self._aim and not self.timeline.holds(self._aim) and self.timeline.older:
            self._skip = 0
            return await self._read_timeline(subject, asked)
        if first:
            self.listing.follow.on = self.timeline.running and not self._aim
        self._settle_selection(first)
        self.render_rows()
        if self._busy:
            self._busy = False
            self.listing.follow.held = self.listing.keys_held()
            self._draw_note()
        self._refresh_reading()
        self.post_message(self.Loaded())
        return True

    async def _search_run(self, subject: Subject, needle: str) -> None:
        if needle != self._found:
            self._search = words.SEARCHING
            self._draw_note()
        try:
            found = await self.link.get(subject.api("search", q=needle))
        except LinkError:
            self._search = words.SEARCH_FAILED
        else:
            self._search, self._found = "", needle
            self._hits = {str(match["key"]): str(match["line"]) for match in found["matches"]}
        self.render_rows()

    def _settle_selection(self, first: bool) -> None:
        timeline = self.timeline
        if timeline is None:
            return
        wanted = self._aim
        if wanted:
            self._aim = ""
            if not timeline.holds(wanted):
                wanted = ""
        elif self.filters.problems:
            if self.selected not in timeline.keys(problems=True):
                wanted = timeline.failure_of(self.selected) or timeline.newest(problems=True)
        elif timeline.turn_of(self.selected):
            wanted = timeline.turn_of(self.selected)
        elif first:
            wanted = timeline.newest()
        if wanted:
            self._select(wanted)

    def _select(self, key: str) -> None:
        self.selected = self.listing.follow.aimed = key
        if self.timeline is not None:
            opened = self.timeline.folds_of(key)
            self._folds = {name: shown for name, shown in self._folds.items() if shown or name not in opened}

    def render_rows(self) -> None:
        timeline = self.timeline
        if timeline is None:
            return
        self.listing.display = self.reading.display = not self.raw
        self.raw_view.display = self.raw
        if not self.raw:
            self.selected = self.listing.draw(timeline, self.filters, self._hits, self._folds, self.selected)
            self.listing.display = bool(self.listing.lines_shown)
        self._draw_note()

    def _draw_note(self) -> None:
        timeline = self.timeline
        if timeline is None or self.subject is None:
            return
        bar = bar_text(timeline, self.filters, clean(self.filters.item), self.raw)
        if timeline.running and not self.raw:
            bar.append("\n").append_text(follow_text(self.listing.follow.on, self.listing.arrived))
        self.query_one("#activity-bar", Static).update(bar)
        notes = [self._note, self._search]
        if not self.listing.lines_shown and not self.raw and self._search != words.SEARCHING:
            empty = words.empty_text(timeline, self.filters, self.subject, time.time())
            notes.append(words.READING if self._busy else empty)
        self.query_one("#activity-note", Static).update(Text("\n".join(note for note in notes if note)))

    def tick(self) -> None:
        self.reading.tick()
        if self.timeline is not None and self.timeline.running and not self.raw:
            self.listing.retime()

    def _refresh_reading(self) -> None:
        if self.selected and (self.selected != self.reading.key or self.reading.unsettled):
            self._open_reading()

    def _open_reading(self) -> None:
        if self.subject is not None:
            turn = self.timeline is not None and self.selected in self.timeline.rows
            reading = self.reading.read(self.subject, self.selected, turn, self.listing.line(self.selected))
            self.run_worker(reading, exclusive=True, group="reading", exit_on_error=False)

    @on(OptionList.OptionHighlighted, "#activity-list")
    def _moved(self, event: OptionList.OptionHighlighted) -> None:
        event.stop()
        self.listing.note_moves()
        line = self.listing.line(self.listing.at)
        if line is not None and line.readable and line.key != self.reading.key:
            self.selected = line.key
            self._later("read", READ_AFTER_S, lambda: self.selected == self.reading.key or self._open_reading())
        self._draw_note()

    @on(OptionList.OptionSelected, "#activity-list")
    def _chosen(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        line = self.listing.line(str(event.option.id))
        if line is None:
            return
        if line.kind in HEADINGS:
            self._folds[line.key] = not line.open
            self.render_rows()
        elif line.kind == "older":
            self._widen(max(0, int(line.data["older"]) - ITEMS_PAGE), None)
        else:
            self.reading.focus()

    def _widen(self, skip: int, then: Callable[[], None] | None) -> None:
        if self.subject is not None:
            self.run_worker(
                self._read_older(self.subject, skip, then), exclusive=True, group="older", exit_on_error=False
            )

    async def _read_older(self, subject: Subject, skip: int, then: Callable[[], None] | None) -> None:
        before, self._skip = self._skip, skip
        read = await self._read_timeline(subject, self.filters)
        self._note = "" if read else words.OLDER_FAILED
        if not read:
            self._skip = before
        self._draw_note()
        if read and then is not None:
            then()

    def _refilter(self, filters: Filters) -> None:
        needs = (filters.whole and not self.filters.whole) or filters.logs != self.filters.logs
        searches = filters.needle != self.filters.needle
        self.filters, self._note = filters, ""
        if searches:
            self._hits, self._search, self._found = {}, "", ""
        self._busy = needs or searches
        self.listing.follow.aimed = self.selected
        self._settle_selection(False)
        self.render_rows()
        self.listing.follow.held = self.listing.keys_held()
        self._draw_note()
        if searches:
            self._later("search", SEARCH_AFTER_S, self._reread)
        elif needs:
            self.open(quiet=True)
        elif self.selected != self.reading.key:
            self._open_reading()

    def problems(self, on: bool) -> None:
        if on and self.raw:
            self.raw = False
        self._refilter(replace(self.filters, problems=on))

    def aim(self, key: str) -> None:
        self.raw = False
        self.filters = replace(self.filters, query="", item="", problems=False)
        self.listing.follow.on = False
        self._aim = key
        if self.timeline is None:
            return
        if not self.timeline.holds(key):
            self.open(quiet=True)
            return
        self._settle_selection(False)
        self.render_rows()
        self._refresh_reading()

    def action_step(self, by: int) -> None:
        listing = self.raw_view.listing if self.raw else self.listing
        listing.action_cursor_down() if by > 0 else listing.action_cursor_up()

    def action_next_problem(self) -> None:
        if self.timeline is None:
            return
        at = next_problem(self.listing.lines_shown, self.listing.highlighted or 0)
        if at >= 0:
            self.listing.highlighted = at
        elif self.timeline.problems and not self.filters.problems:
            self.problems(True)
        else:
            self.notify(words.NO_PROBLEMS, title="groom")

    def action_search(self) -> None:
        self.query_one(ActivitySearch).reveal()

    @on(ActivitySearch.Left)
    def _left_search(self) -> None:
        self.focus_list()

    @on(Input.Changed, "#activity-search")
    def _searched(self, event: Input.Changed) -> None:
        event.stop()
        self._refilter(replace(self.filters, query=event.value))

    def action_pick_item(self) -> None:
        timeline = self.timeline
        if timeline is None:
            return
        if timeline.older:
            self._widen(0, self.action_pick_item)
            return
        names = [str(item["work_id"]) for item in reversed(timeline.items) if item["work_id"]]
        choices = [("", "All work items"), *((name, clean(name)) for name in names)]

        def chosen(name: str | None) -> None:
            if name is not None:
                self._refilter(replace(self.filters, item=name))

        self.app.push_screen(Picker("Work items of this run", choices, self.filters.item), chosen)

    def action_toggle_steps(self) -> None:
        self._folds = {key: shown for key, shown in self._folds.items() if not key.startswith("steps:")}
        self._refilter(replace(self.filters, steps=not self.filters.steps))

    def action_toggle_logs(self) -> None:
        self._refilter(replace(self.filters, logs=not self.filters.logs))

    def action_toggle_raw(self) -> None:
        self.raw = not self.raw
        self.render_rows()
        self.open(quiet=True)
        self.focus_list()

    def action_open_next(self) -> None:
        if self.reading.next:
            self.aim(self.reading.next)

    def action_clear_filters(self) -> None:
        self.query_one(ActivitySearch).hide()
        self._refilter(replace(self.filters, query="", item="", problems=False))
        self.focus_list()

    def action_back_to_live(self) -> None:
        if self.timeline is not None and (newest := self.timeline.newest(self.filters.problems)):
            self.listing.follow.on = self.timeline.running
            self._select(newest)
            self.render_rows()
            self._refresh_reading()
