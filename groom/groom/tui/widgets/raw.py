from __future__ import annotations

from collections.abc import Coroutine

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import OptionList, Static

from groom.tui.clean import clean
from groom.tui.link import Frame, Link, LinkError
from groom.tui.reading import raw_note
from groom.tui.subject import Subject
from groom.tui.widgets.options import sync_options
from groom.tui.widgets.selectable import SelectableOptionList

READING = "Reading this run's records…"
FAILED = "The records of this run could not be read.\nThe timeline still works. Press R to try again."
OLDER_FAILED = "Older records could not be read. Enter tries again."
OLDER = "Load older records"
OLDER_KEY = "older"
TONES = {"bad": "red", "warn": "yellow"}


def record_text(record: Frame) -> Text:
    text = Text(no_wrap=True, overflow="ellipsis")
    text.append(f"{clean(record['time'])} ", style="dim")
    text.append(f"{clean(record['kind']):<7}", style="bold")
    text.append(f"{clean(record['node'])}  ", style="cyan")
    return text.append(clean(record["text"]).replace("\n", " "), style=TONES.get(record["tone"], ""))


class RawView(Vertical):
    DEFAULT_CSS = """
    RawView { height: auto; }
    RawView Static { height: auto; }
    RawView OptionList { height: auto; max-height: 30; border: none; padding: 0; }
    """

    BINDINGS = [Binding("m", "toggle_metrics", "Metric samples")]

    def __init__(self, link: Link) -> None:
        super().__init__(id="raw")
        self.subject: Subject | None = None
        self.link = link
        self.metrics = False
        self._records: list[Frame] = []
        self._page: Frame | None = None
        self._next = ""
        self._older = OLDER
        self._cache: dict[str, Text] = {}

    def compose(self) -> ComposeResult:
        yield Static(id="raw-note")
        yield SelectableOptionList(id="raw-list")

    @property
    def listing(self) -> OptionList:
        return self.query_one("#raw-list", OptionList)

    def clear(self) -> None:
        self.app.workers.cancel_group(self, "raw")
        self._empty()

    def _empty(self) -> None:
        self._records, self._page, self._next, self._older = [], None, "", OLDER
        self._draw("")

    def _draw(self, words: str) -> None:
        page = self._page
        note = raw_note(page["total"], page["metric_samples"], self.metrics, len(self._records)) if page else words
        self.query_one("#raw-note", Static).update(Text(note, style="dim"))
        items = [(str(record["key"]), record_text(record)) for record in self._records]
        if self._next:
            items.append((OLDER_KEY, Text(self._older, style="yellow")))
        self.listing.display = bool(items)
        self._cache = sync_options(self.listing, items, self._cache)

    async def load(self, subject: Subject, quiet: bool) -> None:
        self.subject = subject
        if not (quiet and self._page):
            self._empty()
            self._draw(READING)
        try:
            page = await self.link.get(subject.api("records", metrics=str(int(self.metrics))))
        except LinkError:
            if self._page is None:
                self._draw(FAILED)
            return
        held = {record["key"] for record in self._records}
        fresh = [record for record in page["records"] if record["key"] not in held]
        if self._page is None or len(fresh) == len(page["records"]):
            self._records, self._next = list(page["records"]), page["next"]
        else:
            self._records = fresh + self._records
        self._page = page
        self._draw("")

    async def load_older(self, subject: Subject) -> None:
        if not self._next:
            return
        try:
            page = await self.link.get(subject.api("records", metrics=str(int(self.metrics)), before=self._next))
        except LinkError:
            self._older = OLDER_FAILED
        else:
            held = {record["key"] for record in self._records}
            self._records += [record for record in page["records"] if record["key"] not in held]
            self._next, self._older = page["next"], OLDER
        self._draw("")

    @on(OptionList.OptionSelected, "#raw-list")
    def _chosen(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        if event.option.id == OLDER_KEY and self.subject is not None:
            self._run(self.load_older(self.subject))

    def _run(self, reading: Coroutine[None, None, None]) -> None:
        self.run_worker(reading, exclusive=True, group="raw", exit_on_error=False)

    def action_toggle_metrics(self) -> None:
        self.metrics = not self.metrics
        if self.subject is not None:
            self._run(self.load(self.subject, quiet=False))
