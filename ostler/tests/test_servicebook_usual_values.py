"""An input that a journey does not name is sent as the usual value its book gives."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

from ostler.servicebook import Action, Answer, Carries, Command, Condition, Endpoint, Entry, Field, OneOf, unique
from ostler.servicebook.play import Player


class OpenList(Action):
    email = Field(str, example=unique("reader-{}@example.com"))
    starred = Condition({"plain": Carries(starred=False), "no answer": Carries(starred="soon")}, code="app.py::open")
    note = Condition({"no note": Carries(note=None), "a note": Carries(note="hello")}, code="app.py::open")


class OpenListRoute(Endpoint):
    route = "POST /lists"
    takes = {"email": OpenList.email, "starred": OpenList.starred, "note": OpenList.note}

    def result(self) -> Answer:
        return Answer(201)


class CheckList(Command):
    entry = Entry("lists", "command", address="lists")
    typed = "lists check"
    words = OneOf("missing", "surplus", alone="the person types them")
    takes = {"words": words}

    def result(self) -> Answer:
        return Answer(0)


def filled(of: Any) -> dict[str, Any]:
    return Player.filled(cast(Player, SimpleNamespace(value=lambda given, _: given)), of, {}, None)


def test_an_input_a_condition_carries_is_sent_as_its_first_value_says() -> None:
    sent = filled(OpenListRoute)

    assert sent["starred"] is False
    assert sent["note"] is None


def test_an_example_made_unique_is_new_for_each_request() -> None:
    first, second = filled(OpenListRoute)["email"], filled(OpenListRoute)["email"]

    assert first.startswith("reader-")
    assert first != second


def test_a_word_a_person_usually_leaves_out_is_not_typed() -> None:
    assert filled(CheckList) == {"words": None}
