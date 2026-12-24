"""A step of a journey says which case of a condition holds, and what the app gives is held to that case."""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from ostler.servicebook import pages, until
from ostler.servicebook.judging import Failed
from ostler.servicebook.loading import BookError
from ostler.servicebook.pages import Open, Pages
from ostler.servicebook.play import Player
from ostler.servicebook.report import Report
from ostler.servicebook.seen import read_snapshot
from ostler.servicebook.stack import Stack
from ostler.servicebook.values import Asked
from ostler.servicebook.wire import Said
from servicebook_desk import alone, lay_typed

FILES = {
    "shared/__init__.py": "format = 1\n",
    "store/service.py": (
        "from ostler.servicebook import Entry, Service\n"
        "service = Service('store', format=1, about='Keeps.', app='store', entries=(Entry('api', 'http', address='store'),))\n"
    ),
    "store/orders.py": '''
from __future__ import annotations
from typing import Literal
from ostler.servicebook import Action, Actor, Answer, Carries, Condition, Endpoint, Field, From, Gives, Interaction, OneOf, Part, Screen, Shows

supplier = Actor("supplier")


class Listed(Gives):
    reached: bool


class Gather(Action):
    """Reads the orders and says whether the plan holds one more."""
    allowance: Literal["room left", "full"] = Condition({"room left": supplier, "full": supplier}, code="a.go::A")
    source = "a.go::A"

    def result(self) -> Listed:
        return Listed(reached=self.allowance == "full")


class Orders(Answer, code=200):
    quotaReached: bool


class ListOrders(Endpoint):
    """Lists the orders."""
    route = "GET /orders"
    gathered: Listed = From(Gather)
    source = "a.go::A"

    def result(self) -> Orders:
        return Orders(quotaReached=self.gathered.reached)


class Removed(Answer, code=204):
    pass


class Broken(Answer, code=500):
    pass


class RemoveRoom(Endpoint):
    """Removes a room."""
    route = "DELETE /rooms/{room}"
    takes = {"room": Field(str)}
    parent: Literal["an id", "the id of no room"] = Condition(
        {"an id": Carries(room="r-1"), "the id of no room": Carries(room="r-2")}, code="a.go::A")
    source = "a.go::A"

    def result(self) -> Removed | Broken:
        return Removed() if self.parent == "an id" else Broken()


class House(Screen):
    """The house."""
    path = "/house"
    remove = Part("button", "Remove")
    notice = Part("alert", "Failed")


class Shelf(Screen):
    """The shelf of orders."""
    path = "/shelf"
    title = Part("heading", "Orders")
    notice = Part("alert", "Failed")
    loaded: Literal["read", "lost"] = OneOf("read", "lost", code="a.tsx::A")
    source = "a.tsx::A"

    def result(self) -> Shows:
        return Shows(Shelf.title) if self.loaded == "read" else Shows(Shelf.notice)


class PressRemove(Interaction):
    """Removes the room on the screen."""
    on = House
    touches = (House.remove,)
    asking: Literal["none", "some"] = OneOf("none", "some", code="a.tsx::A")

    def result(self) -> Shows:
        return Shows(House.remove) if self.asking == "none" else Shows(House.notice)
''',
}


@pytest.fixture
def played(tmp_path: Path) -> Iterator[tuple[Player, Any]]:
    with alone():
        library = lay_typed(tmp_path, "casework", FILES)
        library.book("services.casework.store")
        player = Player(library, Stack(tmp_path / "stack.yml", {}, tmp_path), Report("services.casework.store", "local", lambda _: None))
        yield player, importlib.import_module("services.casework.store.orders")


def answers(player: Player, monkeypatch: pytest.MonkeyPatch, code: int, data: Any = None) -> None:
    monkeypatch.setattr(player, "send", lambda *_: Said(code, "" if data is None else "{}", data))


def test_a_condition_of_an_inner_layer_holds_as_the_step_says(played: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    player, book = played
    answers(player, monkeypatch, 200, {"quotaReached": True})

    assert player.perform(book.ListOrders.by(None, expect=book.ListOrders.case(allowance="full"))).quotaReached is True


def test_an_answer_of_another_case_is_a_finding(played: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    player, book = played
    answers(player, monkeypatch, 200, {"quotaReached": False})

    with pytest.raises(Failed):
        player.perform(book.ListOrders.by(None, expect=book.ListOrders.case(allowance="full")))


def test_the_case_holds_for_its_step_alone(played: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    player, book = played
    answers(player, monkeypatch, 200, {"quotaReached": True})
    player.perform(book.ListOrders.by(None, expect=book.ListOrders.case(allowance="full")))

    with pytest.raises(Failed):
        player.perform(book.ListOrders.by(None))


def test_a_wait_holds_the_answer_to_the_case_it_expects(played: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    player, book = played
    answers(player, monkeypatch, 200, {"quotaReached": False})

    with pytest.raises(Failed):
        player.perform(until(book.ListOrders.by(None, expect=book.ListOrders.case(allowance="full")), lambda _: True, within="1 second"))


@pytest.mark.parametrize(("loaded", "page"), [("read", '- heading "Orders"'), ("lost", '- alert "Failed"')])
def test_a_wait_holds_the_page_to_the_case_it_expects(
    played: Any, monkeypatch: pytest.MonkeyPatch, loaded: str, page: str
) -> None:
    player, book = played
    monkeypatch.setattr(pages, "SHOWS_SECONDS", 0.2)
    monkeypatch.setattr(player, "account", lambda _: SimpleNamespace(known=dict, proof=None))
    monkeypatch.setattr(player, "asked", lambda *_: Asked(None, {}))
    monkeypatch.setattr(player, "pages", Pages(player))
    monkeypatch.setattr(player.pages, "window", lambda _: Open(None, SimpleNamespace(wait_for_timeout=lambda _: None), book.Shelf))
    monkeypatch.setattr(player.pages, "snapshot", lambda _: read_snapshot(page))
    other = "lost" if loaded == "read" else "read"

    def waited(case: str) -> Any:
        return player.perform(until(book.Shelf.by(book.supplier, expect=book.Shelf.case(loaded=case)), lambda _: True, within="1 second"))

    assert waited(loaded).seen is not None
    with pytest.raises(Failed):
        waited(other)


def test_the_step_says_what_a_sent_value_stands_for(played: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    player, book = played
    answers(player, monkeypatch, 500)

    said = player.perform(book.RemoveRoom.by(None, room="r-1", expect=book.RemoveRoom.case(parent="the id of no room")))

    assert said.code == 500


def test_what_follows_an_action_of_a_page_is_held_to_the_case(played: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    player, book = played
    monkeypatch.setattr(player, "pages", SimpleNamespace(perform=lambda of, *_: [
        str(row.out[0]) for row in player.judge.outcomes.meant(of, Asked(None, {}))]))

    usual = player.perform(book.PressRemove.by(None))
    told = player.perform(book.PressRemove.by(None, expect=book.PressRemove.case(asking="some")))

    assert len(usual) == len(told) == 1
    assert usual != told


@pytest.mark.parametrize(("expected", "told"), [
    (lambda book: book.ListOrders.case(quota="full"), "names 'quota', and what ListOrders tells apart is allowance"),
    (lambda book: book.ListOrders.case(allowance="fulll"), "gives 'allowance' a value it never has: room left, full"),
    (lambda book: book.RemoveRoom.case(parent="an id"), "a case of another element"),
])
def test_a_case_the_element_does_not_have_is_refused_in_words(played: Any, expected: Any, told: str) -> None:
    player, book = played

    with pytest.raises(BookError, match=told):
        player.perform(book.ListOrders.by(None, expect=expected(book)))
