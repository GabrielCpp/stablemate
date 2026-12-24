"""A journey holds the number of calls the gate saw for an endpoint."""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from ostler.servicebook import asked, counting
from ostler.servicebook.counting import bad_counts
from ostler.servicebook.judging import Failed
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.play import Player
from ostler.servicebook.report import Report
from ostler.servicebook.stack import Part, Stack
from servicebook_desk import alone, lay_typed

FILES = {
    "shared/__init__.py": "format = 1\n",
    "store/service.py": (
        "from ostler.servicebook import Entry, Service\n"
        "service = Service('store', format=1, about='Keeps.', app='store', "
        "entries=(Entry('api', 'http', address='store'), Entry('side', 'http', address='side')))\n"
    ),
    "store/keep.py": (
        "from ostler.servicebook import Answer, Command, Endpoint\n\n"
        "class Kept(Answer, code=200):\n    pass\n\n"
        "class ReadKept(Endpoint):\n    route = 'GET /kept/{id}'\n\n    def result(self) -> Kept:\n        return Kept()\n\n"
        "class Purge(Command):\n    typed = 'purge'\n"
    ),
}


class Gate(Stack):
    heard: list[tuple[str, ...]]

    def behind(self, address: str) -> Part:
        return Part(address, address, "")

    def calls(self, since: int = 0) -> list[dict[str, Any]]:
        return [{"caller": "", **dict(zip(("service", "method", "path", "body"), call, strict=False))} for call in self.heard][since:]


@pytest.fixture
def played(tmp_path: Path) -> Iterator[tuple[Player, Gate, Any]]:
    with alone():
        library = lay_typed(tmp_path, "countwork", FILES)
        library.book("services.countwork.store")
        stack = Gate(tmp_path / "stack.yml", {}, tmp_path)
        stack.heard = []
        player = Player(library, stack, Report("services.countwork.store", "local", lambda _: None))
        yield player, stack, importlib.import_module("services.countwork.store.keep")


def test_it_counts_the_calls_since_the_journey_began_and_then_since_the_last_count(played: Any) -> None:
    player, stack, book = played
    stack.heard.append(("store", "GET", "/kept/old"))
    player.entries.begin(empty=False)
    stack.heard.append(("side", "GET", "/kept/CASE-1?full=1"))
    stack.heard.append(("elsewhere", "GET", "/kept/CASE-1"))
    stack.heard.append(("store", "POST", "/kept/CASE-1"))

    player.perform(asked(book.ReadKept))
    player.perform(asked(book.ReadKept, times=0))
    stack.heard.append(("store", "GET", "/kept/CASE-2"))
    player.perform(asked(book.ReadKept))


def test_path_parameters_narrow_the_count_to_that_path(played: Any) -> None:
    player, stack, book = played
    player.entries.begin(empty=False)
    stack.heard += [("store", "GET", "/kept/CASE-1"), ("store", "GET", "/kept/a%20b")]

    player.perform(asked(book.ReadKept, id="a b"))


def test_a_call_a_gateway_passes_on_under_its_own_prefix_counts_for_the_route(played: Any) -> None:
    player, stack, book = played
    stack.parts = {"door": Part("door", "door", "", forwards={"/api": "store", "/old": "store/kept", "/side": "elsewhere"})}
    player.entries.begin(empty=False)
    stack.heard += [("store", "GET", "/api/kept/CASE-1"), ("store", "GET", "/old/CASE-1"), ("store", "GET", "/side/kept/CASE-1")]

    player.perform(asked(book.ReadKept, times=2, id="CASE-1"))


def test_a_call_made_twice_is_a_finding_that_lists_both(played: Any) -> None:
    player, stack, book = played
    player.entries.begin(empty=False)
    stack.heard += [("store", "GET", "/kept/1"), ("store", "GET", "/kept/2")]

    with pytest.raises(Failed) as failed:
        player.perform(asked(book.ReadKept))

    assert failed.value.mismatch.book == "is asked once"
    assert failed.value.mismatch.service == "was asked 2 times: GET /kept/1, GET /kept/2"


def test_a_call_that_never_comes_is_told_after_the_patience(played: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    player, _, book = played
    monkeypatch.setattr(counting, "SHOWS_SECONDS", 0)
    player.entries.begin(empty=False)

    with pytest.raises(Failed, match="was asked 0 times"):
        player.perform(asked(book.ReadKept, times=2))


def test_it_looks_again_until_the_calls_have_come(played: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    player, stack, book = played
    player.entries.begin(empty=False)
    look = stack.calls

    def arriving(since: int = 0) -> list[dict[str, Any]]:
        stack.heard.append(("store", "GET", "/kept/1"))
        return look(since)

    monkeypatch.setattr(stack, "calls", arriving)

    player.perform(asked(book.ReadKept, times=3))


def test_a_call_that_carries_what_the_book_says_is_held(played: Any) -> None:
    player, stack, book = played
    player.entries.begin(empty=False)
    stack.heard.append(("store", "GET", "/kept/1", '{"fields": {"labels": []}, "id": "1"}'))

    player.perform(asked(book.ReadKept, carried={"id": "1", "fields": {"labels": []}}))


@pytest.mark.parametrize(("sent", "told"), [
    (('{"id": "2"}',), 'GET /kept/1 carried {"id": "2"}'),
    (('{"id": "1", "extra": true}',), 'GET /kept/1 carried {"id": "1", "extra": true}'),
    (('{"id"',), "GET /kept/1 carried no JSON that the gate kept"),
    ((), "GET /kept/1 carried no JSON that the gate kept"),
])
def test_a_call_that_carries_something_else_is_a_finding_that_shows_it(played: Any, sent: tuple[str, ...], told: str) -> None:
    player, stack, book = played
    player.entries.begin(empty=False)
    stack.heard.append(("store", "GET", "/kept/1", *sent))

    with pytest.raises(Failed) as failed:
        player.perform(asked(book.ReadKept, carried={"id": "1"}))

    assert failed.value.mismatch.book == 'is asked with {"id": "1"}'
    assert failed.value.mismatch.service == told


def test_a_call_whose_query_holds_what_the_book_says_is_held(played: Any) -> None:
    player, stack, book = played
    player.entries.begin(empty=False)
    stack.heard += [("store", "GET", "/kept/1?fields=a%2Cb&page=1"), ("store", "GET", "/kept/1?page=2&fields=a,b")]

    player.perform(asked(book.ReadKept, times=2, query={"fields": "a,b"}))


@pytest.mark.parametrize(("sent", "told"), [
    ("?fields=a,b,c", "GET /kept/1 carried fields=a,b,c"),
    ("?fields=a,b&fields=c", "GET /kept/1 carried fields=a,b and c"),
    ("?page=1", "GET /kept/1 carried no fields"),
    ("?fields=", "GET /kept/1 carried fields="),
])
def test_a_query_that_holds_something_else_is_a_finding_that_shows_it(played: Any, sent: str, told: str) -> None:
    player, stack, book = played
    player.entries.begin(empty=False)
    stack.heard.append(("store", "GET", f"/kept/1{sent}"))

    with pytest.raises(Failed) as failed:
        player.perform(asked(book.ReadKept, query={"fields": "a,b"}))

    assert failed.value.mismatch.book == "is asked with fields=a,b"
    assert failed.value.mismatch.service == told


@pytest.mark.parametrize("said", [{"carried": {}}, {"query": {"fields": "a"}}])
def test_no_call_carries_anything(said: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="carried"):
        asked(object, times=0, **said)


def test_a_path_parameter_the_route_has_not_is_refused(played: Any) -> None:
    player, _, book = played
    with pytest.raises(BookError, match="has no path parameter key"):
        player.perform(asked(book.ReadKept, key="CASE-1"))


def test_only_an_http_endpoint_is_counted(played: Any) -> None:
    player, _, book = played
    with pytest.raises(BookError, match="Purge is none"):
        player.perform(asked(book.Purge))


@pytest.mark.parametrize("times", [-1, 1.5, True])
def test_a_count_that_is_no_whole_number_is_refused(times: Any) -> None:
    with pytest.raises(ValueError, match="whole number"):
        asked(object, times=times)


def test_the_check_names_a_bad_count_before_any_play(tmp_path: Path) -> None:
    files = {**FILES, "store/proving/journeys.py": (
        "from ostler.servicebook import Journey, asked\n"
        "from ..keep import ReadKept\n\n"
        "class Twice(Journey):\n    def steps(self):\n        yield asked(ReadKept, times=-1)\n"
        "        yield asked(ReadKept, times=2)\n"
    )}
    with alone():
        lay_typed(tmp_path, "countwork", files)
        found = list(bad_counts(Library(tmp_path).book("services.countwork.store")))

    assert found == ["store/proving/journeys.py:6 asks for -1 calls: times is a whole number, 0 or more"]
