"""A whole desktop play of a small real window, on the system the test runs on.

It needs a desktop, ffmpeg and the `desktop` dependency group, so `make test-desktop` runs it
and the plain suite does not collect it.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any, Iterator

import pytest

from ostler.book import ASSERTIVE, POLITE, DesktopSurface, Environment, Screen, Viewport
from ostler.book.desktopsession import session_of
from ostler.book.screen import Button, Check, Field, Text

SMALL = Viewport("small", 500, 420)


class Page(Screen):
    root = Text("size")
    title = Field("title", "Title")
    save = Button("save", "Save")
    refuse = Button("refuse", "Refuse")
    more = Button("more", "More")
    keep = Button("keep", "Keep token")
    pinned = Check("pinned", "Pinned")
    said = Text("said", does="the note is saved", announced=POLITE)
    wrong = Text("wrong", does="the note is refused", announced=ASSERTIVE)
    last = Text("last")
    token = Text("token")


class Notes(DesktopSurface):
    command = (sys.executable, str(Path(__file__).with_name("desktop_notes.py")))
    keyring = True
    secrets = "ostler-desktop-notes"


def keychains() -> list[str]:
    """The keychains of the person signed in at a Mac, which a play leaves as they were."""
    if sys.platform != "darwin":
        return []
    return [subprocess.run(["security", verb, "-d", "user"], capture_output=True, text=True, check=True, timeout=60).stdout
            for verb in ("default-keychain", "list-keychains")]


@pytest.fixture
def notes() -> Iterator[Any]:
    before = keychains()
    surface = Notes(Environment(name="local", hosts={}), (Page,), "en")
    surface.start()
    try:
        surface.browser.launch()
        assert keychains() == before
        yield surface.browser
    finally:
        surface.stop()
    assert keychains() == before


def text(window: Any, component: Any) -> str:
    return window.locate(component).shown


def test_a_window_is_filled_pressed_and_read(notes: Any) -> None:
    notes.fill(Page.title, "Buy milk")
    assert notes.value(Page.title) == "Buy milk"
    notes.fill(Page.title, "Milk, at 7:30 (2 L)!")
    notes.press(Page.save)
    notes.until(lambda: text(notes, Page.last) == "last note: Milk, at 7:30 (2 L)!", "the note was not saved")
    assert "checked" not in notes.states(Page.pinned)
    notes.press(Page.pinned)
    notes.until(lambda: "checked" in notes.states(Page.pinned), "the box was not ticked")


def test_an_app_keeps_its_state_through_a_restart_and_loses_it_when_cleared(notes: Any) -> None:
    notes.fill(Page.title, "Milk")
    notes.press(Page.save)
    notes.press(Page.keep)
    notes.until(lambda: text(notes, Page.token) == "token: kept", "the token was not kept")
    notes.restart()
    assert (text(notes, Page.last), text(notes, Page.token)) == ("last note: Milk", "token: kept")
    notes.clear()
    notes.launch()
    assert (text(notes, Page.last), text(notes, Page.token)) == ("last note: none", "token: none")


def test_what_a_screen_reader_hears_is_heard_once_with_its_urgency(notes: Any) -> None:
    notes.fill(Page.title, "Milk")
    notes.press(Page.save)
    assert notes.announcement_faults() == []
    notes.press(Page.refuse)
    assert notes.announcement_faults() == []
    heard = notes.ask("heard")["heard"]
    assert heard == []


def test_a_window_takes_the_size_of_a_step_and_then_its_own(notes: Any) -> None:
    opened = text(notes, Page.root)
    notes.resize(SMALL)
    notes.until(lambda: text(notes, Page.root) == "500 by 420", "the app never laid itself out at the size")
    notes.resize(None)
    notes.until(lambda: text(notes, Page.root) == opened, "the app never went back to its size")


def test_an_opened_part_is_read_or_named_unread(notes: Any) -> None:
    notes.press(Page.more)
    if sys.platform in ("win32", "darwin"):
        notes.until(lambda: "expanded" in {*notes.states(Page.more), *notes.unread(Page.more)}, "the part is neither open nor unread")
        print("expanded is unread" if "expanded" in notes.unread(Page.more) else "expanded is read")


def test_a_play_is_filmed(notes: Any, tmp_path: Path) -> None:
    notes.video_dir = str(tmp_path)
    notes.begin("notes")
    notes.fill(Page.title, "Milk")
    notes.press(Page.save)
    notes.until(lambda: text(notes, Page.last) == "last note: Milk", "the note was not saved")
    shot = notes.screenshot()
    film = notes.finish()
    assert Path(shot).stat().st_size > 1000
    assert Path(film).stat().st_size > 1000


def test_the_system_names_its_own_session() -> None:
    assert session_of().service
