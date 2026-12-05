"""The other books a changed endpoint answers, and the plays that reach it through them."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

from ostler.book.affected import Affected
from ostler.book.dependents import dependents
from ostler.book.reach import screen_calls


def _api() -> Any:
    return importlib.import_module("services.api.service").service


def _web() -> Any:
    return importlib.import_module("services.web.service").service


def test_a_changed_endpoint_plays_every_screen_of_another_book_that_asks_it(root: Path):
    [web], notes = dependents("services.api", _api(), ["AddTodo"])

    form = importlib.import_module("services.web.service").service
    [screen] = [s for s in form.screens if s.__name__ == "AddForm"]
    assert (web.module, web.askers, web.endpoints) == ("services.web", ["AddForm"], ["AddTodo"])
    assert web.only == sorted(screen_calls(_web(), screen)) and web.only
    assert notes == []


def test_an_endpoint_many_screens_ask_plays_each_of_their_books(root: Path):
    found, _ = dependents("services.api", _api(), ["ListUsers"])

    assert [(d.module, d.askers) for d in found] == [("services.kit", ["Assign"]), ("services.web", ["AddForm", "EditForm", "ListPage"])]


def test_a_resource_that_asks_a_changed_endpoint_is_named_with_no_play(root: Path):
    found, _ = dependents("services.api", _api(), ["ReadTodo"])

    infra = next(d for d in found if d.module == "services.infra")
    assert (infra.askers, infra.only, infra.unplayed) == (["Nightly"], [], ["Nightly"])


def test_a_change_no_other_book_asks_has_no_dependent(root: Path):
    assert dependents("services.api", _api(), ["SetClock"]) == ([], [])
    assert dependents("services.api", _api(), []) == ([], [])


def test_the_command_plays_each_dependent_after_the_story_s_own_calls():
    found = Affected("api", "a", "b", False, plan="partial", direct_only=["AddTodo"],
                     dependents=[{"module": "services.web", "only": ["AddTodo", "OpenAdd"]}, {"module": "services.infra", "only": []}])

    assert found.command("services.api").splitlines() == [
        "ostler book run services.api --only AddTodo",
        "ostler book run services.web --only AddTodo,OpenAdd",
    ]
