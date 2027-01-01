"""Recording starts after reset so videos open the first screen once and never film teardown."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from typing import Any, cast

import pytest

from ostler.book import Axes, Done, Scene, request
from ostler.book.backstage import CannotArrange
from ostler.book.cells import play
from ostler.book.cli import fresh as cli_fresh
from ostler.book.cli import renewed
from ostler.book.desktopsurface import DesktopSurface
from ostler.book.environment import Environment
from ostler.book.errors import BookError
from ostler.book.mobilesurface import MobileSurface
from ostler.book.pageanswers import Fulfilling, Rule
from ostler.book.pagesurface import PageSurface
from ostler.book.resets import Resets
from ostler.book.signin import Signin

from book_fakes import Counter as Tally

DAY = date(2026, 11, 4)


class _Counter(Tally):
    def counts(self, step: object) -> bool:
        return step == "bump"


class _FakePage:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    def goto(self, url: str) -> None:
        self.events.append(f"goto:{url}")

    def unroute(self, pattern: str, handler: object = None) -> None:
        self.events.append(f"unroute:{pattern}")


class _FakeBrowser:
    def __init__(self, events: list[str], *, video_dir: str | None = None, trace_dir: str | None = None) -> None:
        self.events = events
        self.video_dir = video_dir
        self.trace_dir = trace_dir
        self.page = _FakePage(events)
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
        return f"{name}.webm" if name else ""

    def offset(self) -> float | None:
        return None

    def taken(self) -> list[Any]:
        return []

    def list_faults(self) -> list[str]:
        return []

    def announcement_faults(self) -> list[str]:
        return []

    def screenshot(self) -> str:
        return ""


class _WebSurface(PageSurface):
    def __init__(self, *, video_dir: str | None = "/tmp/videos", trace_dir: str | None = None) -> None:
        self.events: list[str] = []
        self.screens = ()
        self.lang = ""
        self.environment = Environment("local", {})
        self.fulfilling = Fulfilling()
        self.browser = _FakeBrowser(self.events, video_dir=video_dir, trace_dir=trace_dir)
        self.n = 0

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


class _DesktopBrowser:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self._recording = ""
        self.viewport = None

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
        return f"{name}.mp4" if name else ""

    def offset(self) -> float | None:
        return None

    def taken(self) -> list[Any]:
        return []

    def list_faults(self) -> list[str]:
        return []

    def announcement_faults(self) -> list[str]:
        return []

    def screenshot(self) -> str:
        return ""


class _DeskSurface(DesktopSurface):
    def __init__(self) -> None:
        self.events: list[str] = []
        self.screens = ()
        self.lang = ""
        self.environment = Environment("local", {})
        self.browser = _DesktopBrowser(self.events)
        self.n = 0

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


def _axes(*actions: str) -> Axes[_Counter]:
    scene = Scene("empty", "nothing was done", lambda today: ())
    return Axes[_Counter]("counter", DAY, (scene,), {name: (lambda model, name=name: name.split()[0]) for name in actions},
                          lambda model: str(model.n))


def _service() -> Any:
    return SimpleNamespace(new_model=lambda today: _Counter(today))


def _recordings(events: list[str]) -> list[list[str]]:
    slices: list[list[str]] = []
    current: list[str] | None = None
    for event in events:
        if event.startswith("begin:"):
            current = [event]
        elif event.startswith("finish:"):
            assert current is not None
            current.append(event)
            slices.append(current)
            current = None
        elif current is not None:
            current.append(event)
    return slices


def test_state_matrix_restores_before_recording_and_opens_once_without_blank_reset() -> None:
    surface = _WebSurface(video_dir="/tmp/videos")
    resets = Resets()
    service = _service()

    played = play(
        (_axes("read one", "read two", "bump", "read three"),),
        cast(Any, surface),
        lambda: cli_fresh(service, cast(Any, surface), resets, for_recording=True),
    )

    assert [c.ok for c in played.cells] == [True, True, True, True]
    assert played.arrangements == 2
    assert [c.video for c in played.cells] == [
        "cell-counter-empty-1.webm",
        "cell-counter-empty-1.webm",
        "cell-counter-empty-1.webm",
        "cell-counter-empty-2.webm",
    ]
    assert surface.events.count("open") == 2
    videos = _recordings(surface.events)
    assert len(videos) == 2
    for video in videos:
        assert video.count("open") == 1
        assert not any(e == "restore" or e.startswith("goto:") for e in video)
        assert video[1] == "open"
    assert surface.events.index("restore") < surface.events.index("begin:cell-counter-empty-1")


def test_state_matrix_opens_page_when_not_recording_and_skips_recording_on_cannot_arrange() -> None:
    surface = _WebSurface(video_dir=None, trace_dir=None)
    resets = Resets()
    service = _service()

    played = play(
        (_axes("read one"),),
        cast(Any, surface),
        lambda: cli_fresh(service, cast(Any, surface), resets, for_recording=True),
    )

    assert [c.ok for c in played.cells] == [True]
    assert "open" in surface.events
    assert not any(e.startswith("begin:") for e in surface.events)

    blocked_surface = _WebSurface(video_dir="/tmp/videos")

    def cannot() -> _Counter:
        raise CannotArrange("no test clock")

    skipped = play((_axes("read one"),), cast(Any, blocked_surface), cannot)

    assert skipped.arrangements == 0
    assert skipped.cells[0].skipped == "no test clock"
    assert blocked_surface.events == []


def test_page_surface_reset_for_recording_still_reports_unfired_answers() -> None:
    surface = _WebSurface(video_dir="/tmp/videos")
    surface.fulfilling.rules.append(Rule(request("GET", "/api/todos"), None, "GET /api/todos"))

    with pytest.raises(BookError, match="never sent GET /api/todos"):
        surface.reset_for_recording()

    assert "restore" in surface.events
    assert "open" not in surface.events
    assert surface.fulfilling.rules == []


def test_journey_run_restores_before_recording_without_unrecorded_open() -> None:
    surface = _WebSurface(video_dir="/tmp/videos")
    resets = Resets()
    service = _service()

    model, why = renewed(service, cast(Any, surface), resets, unused=True, for_recording=True)
    assert model is not None and why == ""
    assert "restore" in surface.events
    assert "open" not in surface.events

    Signin.recording(cast(Any, surface), "CreateTodo", world_pending=True)
    surface.finish()

    videos = _recordings(surface.events)
    assert len(videos) == 1
    assert videos[0] == ["begin:CreateTodo", "open", "finish:CreateTodo"]
    assert surface.events.count("open") == 1

    surface.events.clear()
    resets.clean = False
    model, why = renewed(service, cast(Any, surface), resets, unused=False, for_recording=False)
    assert model is not None and why == ""
    assert "restore" in surface.events
    assert "open" in surface.events


def test_desktop_cells_reset_and_open_before_starting_recording() -> None:
    surface = _DeskSurface()
    resets = Resets()
    service = _service()

    played = play(
        (_axes("bump", "read one"),),
        cast(Any, surface),
        lambda: cli_fresh(service, cast(Any, surface), resets, for_recording=True),
    )

    assert [c.ok for c in played.cells] == [True, True]
    assert played.arrangements == 2
    assert surface.events == [
        "restore",
        "open",
        "begin:cell-counter-empty-1",
        "step:bump",
        "finish:cell-counter-empty-1",
        "restore",
        "open",
        "begin:cell-counter-empty-2",
        "step:read",
        "finish:cell-counter-empty-2",
    ]


def test_mobile_surface_reset_for_recording_restores_without_double_open() -> None:
    events: list[str] = []

    class _App(MobileSurface):
        def __init__(self, *, video_dir: str | None) -> None:
            self.screens = ()
            self.lang = ""
            self.environment = Environment("local", {})
            self.browser = SimpleNamespace(video_dir=video_dir, begin=lambda n: events.append(f"begin:{n}"))

        def restore(self) -> None:
            events.append("restore")

        def open(self) -> None:
            events.append("open")

    recording = _App(video_dir="/tmp/videos")
    recording.reset_for_recording()
    recording.record("first")
    assert events == ["restore", "begin:first", "open"]

    events.clear()
    plain = _App(video_dir=None)
    plain.reset_for_recording()
    assert events == ["restore", "open"]


def test_set_lang_defers_open_only_while_awaiting_recording() -> None:
    surface = _WebSurface(video_dir="/tmp/videos")
    surface.lang = "en"
    surface.reset_for_recording()
    surface.set_lang("fr")
    assert (surface.lang, surface.browser.lang) == ("fr", "fr")
    assert "open" not in surface.events
    surface.record("Switch")
    assert surface.events[-2:] == ["begin:Switch", "open"]
    surface.events.clear()
    surface.set_lang("de")
    assert surface.events == ["open"]
    surface.events.clear()
    surface.reset()
    surface.set_lang("es")
    assert surface.events[-2:] == ["open", "open"]
    plain = _WebSurface(video_dir=None)
    plain.lang = "en"
    plain.reset_for_recording()
    plain.set_lang("fr")
    assert plain.events.count("open") == 2


def test_resets_ensure_opens_deferred_reset_for_unrecorded_phase() -> None:
    surface = _WebSurface(video_dir="/tmp/videos")
    resets = Resets()
    resets.reset(cast(Any, surface), for_recording=True)
    resets.ensure(cast(Any, surface), for_recording=True)
    assert resets.count == 1
    assert "open" not in surface.events
    resets.ensure(cast(Any, surface))
    assert resets.count == 2
    assert surface.events[-1] == "open"
    resets.ensure(cast(Any, surface))
    resets.ensure(cast(Any, surface), for_recording=True)
    assert resets.count == 2


def test_set_lang_defers_open_after_recording_finish() -> None:
    surface = _WebSurface(video_dir="/tmp/videos")
    surface.lang = "en"
    surface.record("First")
    surface.finish()
    surface.events.clear()
    surface.set_lang("fr")
    assert (surface.lang, surface.browser.lang) == ("fr", "fr")
    assert surface.events == []
    surface.record("Second")
    assert surface.events == ["begin:Second", "open"]
    surface.events.clear()
    surface.set_lang("de")
    assert surface.events == ["open"]
    surface.finish()
    surface.reset()
    surface.finish()
    surface.events.clear()
    surface.set_lang("es")
    assert surface.events == ["open"]

    traced = _WebSurface(video_dir=None, trace_dir="/tmp/traces")
    traced.lang = "en"
    traced.record("Traced")
    traced.finish()
    traced.events.clear()
    traced.set_lang("fr")
    assert (traced.lang, traced.browser.lang) == ("fr", "fr")
    assert traced.events == []
