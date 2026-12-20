from __future__ import annotations

import time
from collections.abc import Mapping

from rich.text import Text

from groom.tui.activity import Filters, Follow, Line, Timeline, lines, newest_shown
from groom.tui.activity_rows import line_text
from groom.tui.widgets.options import sync_options
from groom.tui.widgets.selectable import SelectableOptionList


class TimelineList(SelectableOptionList):
    DEFAULT_CSS = """
    TimelineList { height: auto; max-height: 20; border: none; padding: 0; }
    """

    def __init__(self) -> None:
        super().__init__(id="activity-list")
        self.forget()

    def forget(self) -> None:
        self.timeline: Timeline | None = None
        self.filters = Filters()
        self.lines_shown: list[Line] = []
        self.follow = Follow()
        self._row_cache: dict[str, Text] = {}

    def clear_rows(self) -> None:
        self.forget()
        sync_options(self, [], {})

    def line(self, key: str) -> Line | None:
        return next((line for line in self.lines_shown if line.key == key), None)

    @property
    def at(self) -> str:
        return "" if self.highlighted is None else str(self.get_option_at_index(self.highlighted).id)

    @property
    def newest(self) -> str:
        return newest_shown(self.timeline, self.lines_shown, self.filters.problems) if self.timeline else ""

    def keys_held(self) -> set[str]:
        return self.timeline.keys(self.filters.problems) if self.timeline else set()

    @property
    def arrived(self) -> int:
        return self.follow.arrived(self.keys_held())

    def note_moves(self) -> None:
        if self.timeline is not None and self.timeline.running and self.at:
            self.follow.moved(self.at, self.newest, self.keys_held())

    def catch_up(self) -> None:
        if self.follow.on:
            self.note_moves()

    def draw(
        self, timeline: Timeline, filters: Filters, hits: Mapping[str, str], folds: Mapping[str, bool], selected: str
    ) -> str:
        self.timeline, self.filters = timeline, filters

        def opened(key: str) -> list[Line]:
            return lines(timeline, filters, hits, {**timeline.folds_of(key), **folds})

        self.lines_shown = opened(selected)
        if self.follow.on and timeline.running and (newest := timeline.newest(filters.problems)):
            self.lines_shown = opened(newest)
            selected = self.follow.aimed = self.newest or selected
        now = time.time()
        rows = [(line.key, line_text(line, now, filters.needle)) for line in self.lines_shown]
        self._row_cache = sync_options(self, rows, self._row_cache, selected)
        if self.follow.aimed and self.at != self.follow.aimed:
            self.go_to(self.follow.aimed)
        if not self.follow.on:
            self.follow.aimed = ""
        return selected

    def go_to(self, key: str) -> None:
        at = next((index for index, line in enumerate(self.lines_shown) if line.key == key), None)
        if at is not None:
            self.highlighted = at

    def retime(self) -> None:
        now = time.time()
        for line in self.lines_shown:
            if line.live or line.data.get("kind") == "doing":
                text = line_text(line, now, self.filters.needle)
                if self._row_cache.get(line.key) != text:
                    self.replace_option_prompt(line.key, text)
                    self._row_cache[line.key] = text
