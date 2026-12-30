"""Plays a book's screens in an app that holds the whole screen: a desktop app's window, or an app on a phone. One app is
open at a time, it has no address, and what it shows says which screen it is on."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator, Mapping
from contextlib import suppress
from pathlib import Path
from typing import Any

from ostler.book.labels import as_label
from ostler.book.roles import ROLES
from ostler.book.screen import Component
from ostler.servicebook import signing, words
from ostler.servicebook.following import steady
from ostler.servicebook.acting import CHOSEN, PICKED, TYPED
from ostler.servicebook.around import AroundApp
from ostler.servicebook.asking import layered
from ostler.servicebook.framing import named
from ostler.servicebook.gestures import Upload
from ostler.servicebook.judging import Account
from ostler.servicebook.layout import InWindow
from ostler.servicebook.loading import Book, BookError
from ostler.servicebook.pages import TOLD_ROLES, Open, Pages
from ostler.servicebook.play import Player
from ostler.servicebook.naming import pattern
from ostler.servicebook.seen import Act, acts, part_shown, parts_of, placed
from ostler.servicebook.states import Shows
from ostler.servicebook.values import View
from ostler.servicebook.waiting import patiently

BUILD_SECONDS = 1800
ENTRY_OF = {"radiogroup": "radio", "listbox": "option"}
KIND_OF = {role: kind for kind, role in reversed(ROLES.items())}


def component(part: words.Part, announced: str = "") -> Component:
    return Component(None, KIND_OF.get(part.role, part.role), as_label(part.called), announced=announced)


def built(name: str, command: list[str]) -> None:
    """Builds a desktop app to its end, so the wait for its window counts only the app's own start."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=BUILD_SECONDS, check=False)
    except subprocess.TimeoutExpired as late:
        raise BookError(f"{name} did not build within {BUILD_SECONDS} seconds") from late
    if done.returncode:
        raise BookError(f"{name} did not build, exit {done.returncode}:\n{(done.stderr or done.stdout).strip()[-2000:]}")


class Apps(Pages):
    told_roles, places, surrounds = (TOLD_ROLES | {"text", "checkbox"}) - {"listbox"}, InWindow(), AroundApp

    def __init__(self, player: Player, book: Book, app: words.Entry) -> None:
        super().__init__(player)
        self.book, self.app = book, app
        self.parts = [part for kind in (words.Frame, words.Screen) for of in book.of(kind) for part in of.parts().values()]
        self._scenario_name: str | None = None

    @property
    def surface_kind(self) -> str:
        return str(self.app.kind)

    def _begin_recording(self, driver: Any, safe: str) -> None:
        if not self.video_dir:
            return
        driver.video_dir = self.video_dir
        begin = getattr(driver, "begin", None)
        if callable(begin):
            with suppress(Exception):
                begin(safe)

    def start_scenario(self, safe: str) -> None:
        self._scenario_name = safe
        window = self.open_for.get(0)
        if window is not None and window.page is not None:
            self._begin_recording(window.page, safe)

    def finish_scenario(self, safe: str) -> tuple[Path | None, Path | None, Path | None]:
        self._scenario_name = None
        shot_path: Path | None = None
        video_path: Path | None = None
        window = self.open_for.get(0)
        if window is None or window.page is None:
            return None, None, None
        if self.screenshot_dir:
            candidate = Path(self.screenshot_dir) / f"{safe}-end.png"
            with suppress(Exception):
                png, _ = window.page.picture()
                if png:
                    candidate.write_bytes(png)
            if candidate.is_file() and candidate.stat().st_size > 0:
                shot_path = candidate
        finish = getattr(window.page, "finish", None)
        if callable(finish):
            with suppress(Exception):
                raw_video = str(finish())
                if raw_video:
                    candidate_video = Path(raw_video)
                    if candidate_video.is_file() and candidate_video.stat().st_size > 0:
                        video_path = candidate_video
        return shot_path, video_path, None

    @staticmethod
    def tries(window: Any, seconds: float) -> Iterator[None]:
        return patiently(seconds)

    def window(self, account: Account | None) -> Open:
        if 0 not in self.open_for:
            driver = self._started()
            self.open_for[0] = Open(None, driver)
            if self._scenario_name is not None:
                self._begin_recording(driver, self._scenario_name)
        return self.open_for[0]

    def _started(self) -> Any:
        """The driver of the app, which the stack says how to launch."""
        raise NotImplementedError

    def launched(self, needed: str) -> dict[str, Any]:
        """What the stack gives to launch the app with, once the app is built."""
        stack = self.player.stack
        told = stack.launch(stack.behind(self.app.address).name)
        if not told.get(needed):
            raise BookError(f"{stack.file}: {self.app.address} gives no {needed} to launch")
        if told.get("build"):
            built(str(self.app.address), [str(each) for each in told["build"]])
        return told

    def clear(self) -> None:
        self.window(None).page.clear()

    def stranger(self, of: type[words.Screen], sends: Mapping[str, Any] | None = None) -> View:
        window = self.window(None)
        self.go(window, of, sends)
        self.fit(window, of.viewport)
        return signing.stranger(self, window, of)

    def cases(self, of: type[words.Screen]) -> list[Shows]:
        reader = self.player.judge.outcomes.reader
        rows, _ = reader.rows(of, frozenset(reader.groups(of)))
        return [row.out[0] for row in rows if isinstance(row.out[0], Shows)]

    def at(self, window: Open, of: type[words.Screen]) -> bool:
        """Whether the app shows every part of one of the screen's cases."""
        seen = [each for item in self.snapshot(window) for each in item.all()]
        cases = [[part for part in of.parts().values() if part.when is None and not part.lists]]
        if layered(of):
            cases = [steady(parts_of(case, of)) for case in self.cases(of)]
        return any(due and all(any(part_shown(part, each) for each in seen) for part in due) for due in cases)

    def where(self, window: Open) -> str:
        return self._told(self.glance(window))

    def stands_at(self, window: Open, of: type[words.Screen]) -> None:
        """A window has no address, so what it shows says which screen it is."""

    def touch(self, window: Open, of: type[words.Interaction], sends: Mapping[str, Any]) -> None:
        self.fit(window, of.viewport)
        for each in acts(of):
            if isinstance(each, words.Part):
                self._use(window, named(each, sends.get("email"), sends), sends, self.standing_in(each, sends))
            else:
                self.press(window, of, each, sends)

    @staticmethod
    def standing_in(part: words.Part, sends: Mapping[str, Any]) -> Component | None:
        """The one of many rows or cards the part stands in, told apart by what the step sends."""
        if part.inside is None or not pattern(part.inside.called or ""):
            return None
        return component(named(part.inside, sends.get("email"), sends))

    def _use(self, window: Open, part: words.Part, sends: Mapping[str, Any], within: Component | None) -> None:
        """Acts on one control, giving it the value the step sends under its name. A box already in the state sent is left as it is."""
        value = sends.get(part.name)
        if isinstance(value, Upload):
            self.pick_file(window, part, value, within)
            return
        if part.role in (*TYPED, *CHOSEN) and part.name not in sends:
            raise BookError(f"the {part.role} {part.name} takes a value, and the step sends no {part.name}")
        if part.role == "slider":
            raise BookError(f"the slider {part.name} takes no typed value in an app: move it with Press")
        if part.role in ENTRY_OF:
            window.page.press(component(words.Part(ENTRY_OF[part.role], str(value))), within)
        elif part.role in TYPED or part.role == PICKED and part.name in sends:
            window.page.fill(component(part), str(value), within)
        elif not (isinstance(value, bool) and part.role in ("checkbox", "switch") and self._is_on(window, part) is value):
            window.page.press(component(part), within)

    def pick_file(self, window: Open, part: words.Part, sent: Upload, within: Component | None) -> None:
        raise BookError(f"{part.name} is sent an Upload, which only a browser page and a phone take")

    def _is_on(self, window: Open, part: words.Part) -> bool:
        shown = placed(part, self.snapshot(window))
        if any("checked" in each.unread for each in shown):
            raise BookError(f"the app does not tell whether {part.name} is ticked: send no value, and the step taps it")
        return any("checked" in each.states for each in shown)

    def press(self, window: Open, of: type[words.Interaction], each: Act, sends: Mapping[str, Any]) -> None:
        """Does what is no plain use of a control, the way the app's own system does."""
        raise NotImplementedError
