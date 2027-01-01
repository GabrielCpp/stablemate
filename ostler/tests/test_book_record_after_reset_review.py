from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest

from book_fakes import Counter as Tally
from ostler.book import Axes, Done, Journey, Scene
from ostler.book.cli import build_parser, cmd_run
from ostler.book.environment import Environment
from ostler.book.http import Answer, Endpoint
from ostler.book.pageanswers import Fulfilling
from ostler.book.pagesurface import PageSurface
from ostler.book.played import PlayedBy
from ostler.book.service import Service
from ostler.book.stack import Stack

DAY = date(2026, 11, 4)


class _Counter(Tally):
    def counts(self, request: object) -> bool:
        return request == "bump"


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
        self.lang = ""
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

    def screenshot(self, label: str = "") -> str:
        return ""


class _WebSurface(PageSurface):
    def __init__(self, environment: Environment, lang: str = "") -> None:
        self.events: list[str] = []
        self.screens = ()
        self.lang = lang
        self.environment = environment
        self.fulfilling = Fulfilling()
        self.browser = _FakeBrowser(self.events)
        self.browser.lang = lang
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


class SharedEn(Journey):
    lang = "en"

    def steps(self, today: date) -> tuple[object, ...]:
        return ()


class SwitchLang(Journey):
    lang = "fr"

    def steps(self, today: date) -> tuple[object, ...]:
        return ()


class Ping(Endpoint):
    method = "GET"
    path = "/ping"
    answers = (Answer(200, None, "ok"),)


def _run_with_fake_surface(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    service: Service[Any],
    surface: _WebSurface,
    extra_args: list[str],
) -> int:
    monkeypatch.setattr("ostler.book.cli.broken", lambda svc, name: False)
    monkeypatch.setattr("ostler.book.cli.made_ready", lambda svc, args: (surface, Stack((), str(tmp_path))))
    monkeypatch.setattr("ostler.book.cli.stopped", lambda surf, stack, args: None)
    monkeypatch.setattr("ostler.book.cli.passes_file", lambda root, name: tmp_path / "passes.json")
    monkeypatch.setattr("ostler.book.cli.book_root", lambda cwd: str(tmp_path))
    monkeypatch.setattr("ostler.book.cli.actions_of", lambda svc, name: {})
    monkeypatch.setattr("ostler.book.cli.register_path", lambda name: str(tmp_path / "UNDERSPECIFIED.md"))
    monkeypatch.setattr("ostler.book.cli.stated_by", lambda svc, name: PlayedBy())
    monkeypatch.setattr("ostler.book.cli.read_by", lambda surf: frozenset())
    monkeypatch.setattr("ostler.book.cli.claims_by", lambda surf: {})
    monkeypatch.setattr("ostler.book.cli.record_plays", lambda *a, **kw: None)
    args = build_parser().parse_args(["run", "acme.web", "--out", str(tmp_path), "--no-stack", *extra_args])
    args.environment = Environment("local", {})
    return cmd_run(service, args)


def test_journey_lang_switch_restores_without_unrecorded_open(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env = Environment("local", {})
    surface = _WebSurface(env, lang="en")
    service = Service(
        name="web",
        new_model=lambda today: _Counter(today),
        surface=lambda environment: cast(Any, surface),
        journeys=(SwitchLang,),
        languages=("en", "fr"),
    )

    _run_with_fake_surface(monkeypatch, tmp_path, service, surface, [])

    begin_at = surface.events.index(f"begin:{SwitchLang.title()}")
    before = surface.events[:begin_at]
    assert "restore" in before
    assert "open" not in before


def test_filtered_out_cells_open_page_before_inputs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env = Environment("local", {})
    surface = _WebSurface(env, lang="en")
    scene = Scene("empty", "nothing was done", lambda today: ())
    axes = Axes[_Counter]("counter", DAY, (scene,), {"bump": lambda model: "bump"}, lambda model: str(model.n))
    service = Service(
        name="web",
        new_model=lambda today: _Counter(today),
        surface=lambda environment: cast(Any, surface),
        endpoints=(Ping,),
        matrices=(axes,),
        languages=("en",),
    )
    seen_before_inputs: list[str] = []

    def capture_inputs(*args: Any, **kwargs: Any) -> Any:
        seen_before_inputs.extend(surface.events)
        from ostler.book.inputs import Tried

        return Tried()

    monkeypatch.setattr("ostler.book.cli.play_inputs", capture_inputs)

    _run_with_fake_surface(monkeypatch, tmp_path, service, surface, ["--only", "Ping"])

    page_events = [e for e in seen_before_inputs if e == "open" or e == "goto:about:blank"]
    assert page_events and page_events[-1] == "open"


def test_shared_world_journey_lang_switch_skips_unrecorded_open(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env = Environment("local", {})
    surface = _WebSurface(env, lang="en")
    service = Service(
        name="web",
        new_model=lambda today: _Counter(today),
        surface=lambda environment: cast(Any, surface),
        journeys=(SharedEn, SwitchLang),
        languages=("en", "fr"),
    )

    _run_with_fake_surface(monkeypatch, tmp_path, service, surface, [])

    finish_at = surface.events.index(f"finish:{SharedEn.title()}")
    begin_at = surface.events.index(f"begin:{SwitchLang.title()}")
    between = surface.events[finish_at + 1 : begin_at]
    assert "open" not in between
