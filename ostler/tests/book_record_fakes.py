"""Shared browser and surface fakes for record-after-reset tests."""

from __future__ import annotations

from datetime import date
from typing import Any

from book_fakes import Counter as Tally
from ostler.book import Done
from ostler.book.desktopsurface import DesktopSurface
from ostler.book.environment import Environment
from ostler.book.pageanswers import Fulfilling
from ostler.book.pagesurface import PageSurface

DAY = date(2026, 11, 4)


class BumpCounter(Tally):
    def counts(self, request: object) -> bool:
        return request == "bump"


class FakePage:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    def goto(self, url: str) -> None:
        self.events.append(f"goto:{url}")

    def unroute(self, pattern: str, handler: object = None) -> None:
        self.events.append(f"unroute:{pattern}")


class FakeBrowser:
    def __init__(
        self,
        events: list[str],
        *,
        video_dir: str | None = None,
        trace_dir: str | None = None,
        ext: str = "webm",
    ) -> None:
        self.events = events
        self.video_dir = video_dir
        self.trace_dir = trace_dir
        self.lang = ""
        self.viewport = None
        self.page = FakePage(events)
        self._ext = ext
        self._recording = ""

    def set_offline(self, offline: bool) -> None:
        self.events.append(f"offline:{offline}")

    def resize(self, viewport: object) -> None:
        self.events.append(f"resize:{viewport}")

    def stepping(self) -> None:
        pass

    def begin(self, name: str) -> None:
        self._recording = name
        self.events.append(f"begin:{name}")

    def finish(self) -> str:
        name, self._recording = self._recording, ""
        self.events.append(f"finish:{name}")
        return f"{name}.{self._ext}" if name else ""

    def offset(self) -> float | None:
        return None

    def taken(self) -> list[Any]:
        return []

    def list_faults(self) -> list[str]:
        return []

    def announcement_faults(self) -> list[str]:
        return []

    def screenshot(self, label: str = "") -> str:
        return ""


class _CountingSurface:
    events: list[str]
    n: int

    def restore(self) -> None:
        self.n = 0
        self.events.append("restore")

    def open(self) -> None:
        self.events.append("open")

    def today(self) -> date:
        return DAY

    def perform(self, step: object) -> Done:
        self.events.append(f"step:{step}")
        if step == "bump":
            self.n += 1
        return Done((self.n,))

    def rows(self) -> tuple[object, ...]:
        return (self.n,)


class WebSurface(_CountingSurface, PageSurface):
    def __init__(
        self,
        environment: Environment | None = None,
        lang: str = "",
        *,
        video_dir: str | None = None,
        trace_dir: str | None = None,
    ) -> None:
        self.events = []
        self.screens = ()
        self.lang = lang
        self.environment = environment if environment is not None else Environment("local", {})
        self.fulfilling = Fulfilling()
        self.browser = FakeBrowser(self.events, video_dir=video_dir, trace_dir=trace_dir)
        self.browser.lang = lang
        self.n = 0


class DeskSurface(_CountingSurface, DesktopSurface):
    def __init__(self) -> None:
        self.events = []
        self.screens = ()
        self.lang = ""
        self.environment = Environment("local", {})
        self.browser = FakeBrowser(self.events, ext="mp4")
        self.n = 0
