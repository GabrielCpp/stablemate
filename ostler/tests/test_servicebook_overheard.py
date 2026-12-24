"""A call a page makes by itself is held to what its request may be, and to the failure the journey's step names."""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from ostler.servicebook.calls import Calls, Heard
from ostler.servicebook.judging import Account, Failed
from ostler.servicebook.loading import BookError
from ostler.servicebook.play import Player
from ostler.servicebook.report import Report
from ostler.servicebook.stack import Stack
from servicebook_desk import alone, lay_typed

FILES = {
    "shared/__init__.py": "format = 1\n",
    "store/service.py": (
        "from ostler.servicebook import Entry, Service\n"
        "service = Service('store', format=1, about='Keeps.', app='store', entries=(Entry('api', 'http', address='store'),))\n"
    ),
    "store/pages.py": '''
from __future__ import annotations
from typing import Literal
from ostler.servicebook import (
    Action, Actor, Answer, Carries, Condition, Endpoint, From, Gives, GoesTo, Interaction, Part, Record, Screen, State, Unreachable, Field)

writer = Actor("writer")


class Page(Record):
    title: str = Field(str)


class KeptPages(State):
    """The pages the service keeps."""
    each = Page
    permitted = ("absent", "kept")


class Saved(Gives):
    pass


class Malformed(Gives):
    pass


class StoreGone(Gives):
    pass


class KeepText(Action):
    """Keeps a text the format accepts."""
    text: Literal["a page", "no page"] = Condition(
        {"a page": Carries(title="Milk"), "no page": Carries(title="3")}, code="a.go::A")
    pages: Literal["absent", "kept"] | Unreachable = From(KeptPages, Unreachable, code="a.go::A")
    source = "a.go::A"

    def result(self) -> Saved | Malformed | StoreGone:
        if self.text == "no page":
            return Malformed()
        return StoreGone() if isinstance(self.pages, Unreachable) else Saved()


class Done(Answer, code=200):
    pass


class Refused(Answer, code=400):
    pass


class Broken(Answer, code=500):
    pass


class SavePage(Endpoint):
    """Saves a page."""
    route = "PUT /pages/{page}"
    takes = {"page": Field(str), "title": KeepText.text}
    kept: Saved | Malformed | StoreGone = From(KeepText)
    source = "a.go::A"

    def result(self) -> Done | Refused | Broken:
        match self.kept:
            case Malformed():
                return Refused()
            case StoreGone():
                return Broken()
            case _:
                return Done()


class Desk(Screen):
    """The desk."""
    path = "/desk"
    save = Part("button", "Save")


class Trouble(Screen):
    """The desk after a save that failed."""
    path = "/trouble"
    notice = Part("alert", "Failed")


class PressSave(Interaction):
    """Saves the page on the desk."""
    by = writer
    on = Desk
    touches = (Desk.save,)
    saved: Literal["answered", "broken"] = From(
        SavePage, Unreachable, collapse={"answered": (Done, Refused, Unreachable), "broken": (Broken,)}, code="a.tsx::A")

    def result(self) -> GoesTo:
        return GoesTo(Desk) if self.saved == "answered" else GoesTo(Trouble)
''',
}


@pytest.fixture
def played(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Player, Any]]:
    with alone():
        library = lay_typed(tmp_path, "casework", FILES)
        library.book("services.casework.store")
        stack = SimpleNamespace(at=lambda _: "http://store.test", addresses=lambda: {"store": "http://store.test"}, answering=list)
        player = Player(library, Stack(tmp_path / "stack.yml", {}, tmp_path), Report("services.casework.store", "local", lambda _: None))
        monkeypatch.setattr(player, "stack", stack)
        yield player, importlib.import_module("services.casework.store.pages")


def heard(played: tuple[Player, Any], status: int, sent: str, saved: str | None = None) -> str:
    """The case an answer to the page's own save is, on a step that names the case of the press when `saved` says one."""
    player, book = played
    request = SimpleNamespace(method="PUT", url="http://store.test/pages/p-1", headers={}, post_data=sent)
    answer = SimpleNamespace(
        url=request.url, status=status, text=lambda: "", headers={"content-length": "0"}, all_headers=dict, request=request)

    def follow(of: Any, *_: Any) -> Heard:
        told = Heard(0)
        Calls(player).follow([answer], of, told, Account(book.writer, None))
        return told

    player.pages = SimpleNamespace(perform=follow)
    told = player.perform(book.PressSave.by(book.writer, expect=saved and book.PressSave.case(saved=saved)))
    return next(iter(told.view.met["SavePage", ""] & {"200", "400", "500"}))


@pytest.mark.parametrize("status", [200, 400])
def test_a_text_no_example_spells_may_be_any_the_book_tells_apart(played: tuple[Player, Any], status: int) -> None:
    assert heard(played, status, '{"title": "Bread"}') == str(status)


def test_a_text_an_example_spells_is_that_one(played: tuple[Player, Any]) -> None:
    with pytest.raises(Failed):
        heard(played, 200, '{"title": "3"}')


def test_a_failure_the_step_names_is_an_answer_of_the_call_below(played: tuple[Player, Any]) -> None:
    assert heard(played, 500, '{"title": "Milk"}', "broken") == "500"


@pytest.mark.parametrize("saved", [None, "answered"])
def test_a_failure_the_step_does_not_name_is_a_finding(played: tuple[Player, Any], saved: str | None) -> None:
    with pytest.raises((Failed, BookError)):
        heard(played, 500, '{"title": "Milk"}', saved)
