"""What a scenario reads of a desktop window's text boxes, and the texts an action raises again for a screen reader."""

from __future__ import annotations

from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
from ostler.book.desktop import Accessible
from ostler.servicebook import Shows, words
from ostler.servicebook.loading import BookError
from ostler.servicebook.windows import seen_of
from test_servicebook_windows import MODULE, Window, player_with, root  # noqa: F401


def box(name: str, kind: str, text: str) -> Accessible:
    return Accessible(name, (name,), kind, (0, 0, 1, 1), True, text, (), kind)


def refused(monkeypatch: pytest.MonkeyPatch, played: Any, part: str = "refused") -> Any:
    notes = import_module(f"{MODULE}.window")
    act = played.book.elements["RefuseNote"]
    monkeypatch.setattr(act, "result", lambda self: Shows(
        *notes.CONTROLS, notes.Notes.small, notes.Notes.none_saved, notes.Notes.refused, heard=getattr(notes.Notes, part)))
    return act


def test_a_text_box_gives_a_scenario_what_it_holds_and_a_label_holds_nothing_of_its_own() -> None:
    seen = seen_of([box("Find", "entry", "lost"), box("Saved", "label", "Saved")], [])

    assert [each.value for each in seen] == ["lost", ""]


def test_a_text_the_book_states_as_heard_again_is_listened_for(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    window = Window()
    played, elements, writer = player_with(root, window, monkeypatch)

    played.perform(refused(monkeypatch, played), writer, {"title": "Milk"})
    assert [each for each in window.raised if "Refused Milk" in each] == window.raised != []

    window.shown = [("last note: none", "label")]
    played.perform(elements["SaveNote"], writer, {"title": "Milk"})
    assert window.raised == []


def test_a_text_no_screen_reader_hears_cannot_be_heard_again(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    played, _, writer = player_with(root, Window(), monkeypatch)

    with pytest.raises(BookError, match="none_saved heard"):
        played.perform(refused(monkeypatch, played, "none_saved"), writer, {"title": "Milk"})


def test_a_browser_page_refuses_a_text_heard_again(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    from ostler.servicebook.raising import Unheard

    played, _, _ = player_with(root, Window(), monkeypatch)
    case = refused(monkeypatch, played)().result()

    with pytest.raises(BookError, match="only a desktop play hears"):
        Unheard().hold(case, list(case.given))


def test_what_linux_calls_a_comment_is_the_note_a_book_states() -> None:
    note = Accessible("locked", ("This text is locked.",), "comment", (0, 0, 1, 1), True, "", (), "comment", frozenset())

    assert [each.role for each in seen_of([note], [words.Part("note", "This text is locked.")])] == ["note"]
