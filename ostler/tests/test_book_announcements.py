"""What a desktop play hears the app tell a screen reader, and the size its window plays at, against a fake helper."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from book_fakes import Plain

from ostler.book import ASSERTIVE, POLITE, Action, BookError, Desktop, DesktopSurface, Done, Environment, Interaction, Outcome, Screen, State, Viewport
from ostler.book.desktopsession.linux import LinuxSession
from ostler.book.journey import StepResult
from ostler.book.landing import announce
from ostler.book.phases import Condition, Phase
from ostler.book.runner import attempt
from ostler.book.screen import Button, Text

DAY = date(2026, 12, 16)
NARROW = Viewport("narrow", 900, 800)
OWN = (1024, 768)
POLITELY, ASSERTIVELY = 1, 2


class Pane(Screen):
    root = Text("pane")
    press = Button("press", "Press")
    saved = Text("saved", does="the folder holds the copy", announced=POLITE)
    refused = Text("refused", does="why the folder was refused", announced=ASSERTIVE)
    phases = (Phase("narrow", hides=(press,), when=Condition("the window is narrow", viewport=NARROW)),)


class Act(Interaction[None]):
    screen = Pane
    does = "acts in the pane"


class Answered(Action[None, State]):
    pass


class ActWithNoScreen(Interaction[None]):
    does = "answers a dialog of the system"
    carries = Answered


class ActNarrow(Interaction[None]):
    screen = Pane
    viewport = NARROW
    does = "acts in the narrow pane"


class Window:
    """The app as the helper shows it: its size, the texts it holds and what it tells a screen reader."""

    def __init__(self) -> None:
        self.size = OWN
        self.texts: dict[str, str] = {"pane": "Pane", "press": "Press"}
        self.heard: list[list[Any]] = []
        self.resized: list[tuple[int, int]] = []
        self.on_resize: Any = lambda: None
        self.takes_size = True

    def ask(self, op: str, **fields: Any) -> dict[str, Any]:
        if op == "window":
            return {"ok": True, "window": [0, 0, *self.size], "origin": [0, 0]}
        if op == "resize":
            self.resized.append((fields["width"], fields["height"]))
            self.size = self.resized[-1] if self.takes_size else self.size
            self.on_resize()
        if op == "heard":
            heard, self.heard = self.heard, []
            return {"ok": True, "heard": heard}
        if op == "tree":
            return {"ok": True, "nodes": [self.node([0], "", "frame", "", (0, 0, self.size[0], self.size[1]))]
                    + [self.node([0, at], id, "label", text, (0, 0, 10, 10)) for at, (id, text) in enumerate(self.texts.items())]}
        return {"ok": True}

    @staticmethod
    def node(path: list[int], id: str, role: str, name: str, box: tuple[int, int, int, int]) -> dict[str, Any]:
        return {"path": path, "id": id, "name": name, "role": role, "description": "", "box": box, "text": "", "value": None,
                "states": ["enabled", "sensitive", "showing"], "actions": []}


@pytest.fixture
def window(monkeypatch: pytest.MonkeyPatch) -> Window:
    window = Window()
    monkeypatch.setattr(Desktop, "ask", lambda self, op, **fields: window.ask(op, **fields))
    session = LinuxSession(Path(), log=lambda name: open(os.devnull, "ab"), until=lambda holds, failed: holds())
    monkeypatch.setattr(Desktop, "opened_session", lambda self: session)
    return window


def played(window: Window, acts: Any = lambda: None) -> Any:
    class App(DesktopSurface):
        timeout = 0.0

        def perform(self, step: Any) -> Outcome:
            acts()
            return Done(())

        def watched(self, model: Any) -> tuple[object, ...]:
            return ()

        def rows(self) -> tuple[object, ...]:
            return ()

        def on(self, screen: type[Screen]) -> bool | None:
            return True

    surface = App(Environment(name="local", hosts={}), (Pane,), "en")
    surface.browser.feeding(surface.screens)
    surface.browser.listen()
    return surface


def note(surface: Any, step: Interaction[None]) -> str:
    result = attempt(step, Plain(DAY), surface)
    assert result.ok == (not result.note), result.note
    return result.note


def shows(window: Window, id: str, text: str, *heard: int) -> Any:
    def act() -> None:
        window.texts[id] = text
        window.heard += [[text, urgency] for urgency in heard]
    return act


def test_a_text_heard_once_as_it_appears_passes(window: Window) -> None:
    assert note(played(window, shows(window, "saved", "Saved", POLITELY)), Act()) == ""


def test_an_act_on_no_screen_is_judged_too(window: Window) -> None:
    surface = played(window)
    shows(window, "saved", "Saved")()
    result = StepResult(None, Done(), Done(), (), (), True)

    announce(ActWithNoScreen(), result, surface)

    assert (result.ok, result.note) == (False, "saved appeared and a screen reader heard nothing")


@pytest.mark.parametrize(("heard", "fault"), [
    ((), "saved appeared and a screen reader heard nothing"),
    ((POLITELY, POLITELY), "saved appeared and a screen reader heard it 2 times"),
    ((ASSERTIVELY,), "saved was announced assertive, wanted polite"),
])
def test_a_text_not_heard_once_as_the_book_states_fails_the_step(window: Window, heard: tuple[int, ...], fault: str) -> None:
    assert note(played(window, shows(window, "saved", "Saved", *heard)), Act()) == fault


@pytest.mark.parametrize(("heard", "fault"), [
    ((POLITELY,), ""),
    ((), "saved appeared and a screen reader heard nothing"),
    ((POLITELY, POLITELY), "saved appeared and a screen reader heard it 2 times"),
])
def test_a_text_that_comes_just_after_the_look_is_judged_with_the_next_step(
    window: Window, monkeypatch: pytest.MonkeyPatch, heard: tuple[int, ...], fault: str,
) -> None:
    surface, ask, comes, looks = played(window), window.ask, [shows(window, "saved", "Saved", *heard)], []

    def asked(op: str, **fields: Any) -> dict[str, Any]:
        if op == "tree":
            looks.append(op)
        if op == "heard" and looks and comes:
            comes.pop()()
        return ask(op, **fields)

    monkeypatch.setattr(window, "ask", asked)

    assert note(surface, Act()) == ""
    assert note(surface, Act()) == fault


def test_a_text_that_changes_is_heard_again(window: Window) -> None:
    surface = played(window, lambda: None)
    shows(window, "refused", "No: a", ASSERTIVELY)()
    assert note(surface, Act()) == ""
    shows(window, "refused", "No: b", ASSERTIVELY)()
    assert note(surface, Act()) == ""
    shows(window, "refused", "No: c")()
    assert note(surface, Act()) == "refused changed and a screen reader heard nothing"


def test_a_text_already_shown_is_silent_through_a_resize(window: Window) -> None:
    window.texts["saved"] = "Saved"
    surface = played(window)
    del window.texts["press"]
    assert note(surface, ActNarrow()) == ""

    window.on_resize = lambda: window.heard.append(["Saved", POLITELY])

    assert note(surface, Act()) == "saved was already shown and a screen reader heard it again"


def test_a_text_the_act_raises_again_is_heard_once_more(window: Window) -> None:
    window.texts["refused"] = "No"
    desktop = played(window).browser
    desktop.timeout = 0.05
    name = next(name for name in desktop.announcements.stated if "refused" in name)

    assert desktop.announcement_faults([name]) == [f"{name} appeared and a screen reader heard nothing"]
    window.heard.append(["No", ASSERTIVELY])
    assert desktop.announcement_faults([name]) == []
    window.heard += [["No", ASSERTIVELY]] * 2
    assert desktop.announcement_faults([name]) == [f"{name} appeared and a screen reader heard it 2 times"]
    window.heard.append(["No", ASSERTIVELY])
    assert desktop.announcement_faults() == [f"{name} was already shown and a screen reader heard it again"]


def test_a_text_two_components_state_is_raised_again_for_both(window: Window) -> None:
    window.texts["refused"] = "No"
    desktop = played(window).browser
    desktop.timeout = 0.05
    stated = desktop.announcements.stated
    name = next(name for name in stated if "refused" in name)
    stated["the general one"] = stated[name]
    desktop.listen()

    window.heard.append(["No", ASSERTIVELY])
    assert desktop.announcement_faults([name]) == []
    window.heard.append(["No", ASSERTIVELY])
    assert desktop.announcement_faults() == [f"{each} was already shown and a screen reader heard it again" for each in (name, "the general one")]


def test_a_text_shown_in_two_places_is_heard_once_for_each(window: Window) -> None:
    window.texts["refused"] = "No"
    desktop = played(window).browser
    desktop.timeout = 0.05
    name = next(name for name in desktop.announcements.stated if "refused" in name)

    window.texts |= {"second": "No", "third": "No"}
    window.heard += [["No", ASSERTIVELY]] * 2
    assert desktop.announcement_faults() == []
    window.heard.append(["No", ASSERTIVELY])
    assert desktop.announcement_faults() == [f"{name} was already shown and a screen reader heard it again"]
    window.texts["fourth"] = "No"
    window.heard += [["No", ASSERTIVELY]] * 2
    assert desktop.announcement_faults() == [f"{name} appeared and a screen reader heard it 2 times"]


def test_a_text_that_goes_is_silent(window: Window) -> None:
    window.texts["saved"] = "Saved"
    assert note(played(window, lambda: window.texts.pop("saved")), Act()) == ""


@pytest.mark.parametrize(("heard", "fault"), [
    ((POLITELY,), ""),
    ((ASSERTIVELY,), "saved was announced assertive, wanted polite"),
    ((POLITELY, POLITELY), "saved was already shown and a screen reader heard it again"),
])
def test_a_text_raised_anew_and_gone_before_the_look_is_no_repeat(window: Window, heard: tuple[int, ...], fault: str) -> None:
    def swaps() -> None:
        del window.texts["saved"]
        window.heard += [["Saved", urgency] for urgency in heard]

    window.texts["saved"] = "Saved"
    assert note(played(window, swaps), Act()) == fault


def test_a_text_that_came_and_went_before_the_look_is_not_counted_with_the_next_step(window: Window) -> None:
    acts = [shows(window, "saved", "Saved", POLITELY), lambda: window.heard.append(["Saved", POLITELY])]
    surface = played(window, lambda: acts.pop()())

    assert note(surface, Act()) == ""
    assert note(surface, Act()) == ""


def test_what_the_app_says_before_the_play_listens_is_not_judged(window: Window) -> None:
    shows(window, "saved", "Saved", POLITELY)()
    assert note(played(window), Act()) == ""


def test_an_announcement_the_book_does_not_state_is_left_alone(window: Window) -> None:
    assert note(played(window, lambda: window.heard.append(["Loading", POLITELY])), Act()) == ""


def test_a_step_plays_at_its_viewport_and_the_next_at_the_windows_own_size(window: Window) -> None:
    surface = played(window)

    assert note(surface, Act()) == ""
    assert note(surface, ActNarrow()) == "Pane narrow: press is shown"
    assert surface.viewport == NARROW
    assert note(surface, Act()) == ""

    assert window.resized == [(900, 800), OWN]
    assert surface.viewport is None


def test_a_size_the_display_cannot_hold_is_refused_naming_both(window: Window) -> None:
    with pytest.raises(BookError, match=r"wall is 2560x1440, and the session's display is 1920x1080"):
        played(window).fit(Viewport("wall", 2560, 1440))
    assert window.resized == []


def test_a_window_that_never_takes_the_size_fails(window: Window) -> None:
    surface = played(window)
    window.takes_size = False
    with pytest.raises(BookError, match="never took the size 900x800"):
        surface.fit(NARROW)


def test_the_description_of_a_text_says_how_it_is_announced() -> None:
    assert Pane.refused.describe("en").endswith("announced assertive")
    with pytest.raises(BookError, match="polite or assertive"):
        Text("saved", announced="loudly")
