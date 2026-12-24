"""What a page's calls answered is read from the browser, which keeps no body for an answer that has none."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from playwright.sync_api import Error

from ostler.servicebook import Actor, Call, Endpoint, Field, Frame, From, Interaction, Part, Screen, Shows, Unreachable
from ostler.servicebook.calls import Calls
from ostler.servicebook.invariants_links import cross_book_calls
from ostler.servicebook.judging import Account
from ostler.servicebook.stack import Stack
from ostler.servicebook.values import Mismatch, View
from ostler.servicebook.wire import Said


class Buy:
    """Buys one thing."""


def answered(status: int, headers: dict[str, str] | None = None, method: str = "GET") -> Any:
    def gone() -> str:
        raise Error("No data found for resource with given identifier")

    return SimpleNamespace(status=status, headers=headers or {}, text=gone, request=SimpleNamespace(method=method))


@pytest.mark.parametrize("status", [204, 205, 304])
def test_an_answer_that_never_has_a_body_reads_as_empty(status: int) -> None:
    assert Calls._text(Buy, answered(status)) == ""


def test_an_answer_sent_with_no_body_reads_as_empty() -> None:
    assert Calls._text(Buy, answered(201, {"content-length": "0"})) == ""


def test_an_answer_to_a_head_request_reads_as_empty() -> None:
    assert Calls._text(Buy, answered(200, {"content-length": "12"}, "HEAD")) == ""


def test_an_answer_whose_body_the_browser_dropped_is_told() -> None:
    with pytest.raises(Mismatch, match="its answer was not kept"):
        Calls._text(Buy, answered(200, {"content-length": "12"}))


def taken_as_a_file(kind: str, size: int) -> Any:
    request = SimpleNamespace(method="GET", sizes=lambda: {"responseBodySize": size})
    return SimpleNamespace(status=200, headers={"content-type": kind}, text=lambda: "", request=request)


@pytest.mark.parametrize(("kind", "size", "read"), [
    ("application/pdf", 8013, "a file of 8013 bytes"), ("application/pdf", 5, ""), ("application/json", 40, "")])
def test_an_answer_a_page_took_as_a_file_is_read_by_its_size(kind: str, size: int, read: str) -> None:
    assert Calls._text(Buy, taken_as_a_file(kind, size)) == read


class ListNews(Endpoint):
    """Lists the news."""

    route = "GET /news"


class ReadStory(Endpoint):
    """Reads one story of the news."""

    route = "GET /news/{story}"


class ListWriters(Endpoint):
    """Lists who writes the news."""

    route = "GET /news/writers"


class SendNote(Endpoint):
    """Sends a note."""

    route = "POST /notes"


class Tabs(Frame):
    """The tabs under every screen."""

    reads = (Call(ListNews),)
    home = Part("button", "Home")

    def result(self) -> Shows:
        return Shows(self.home)


class Notes(Screen):
    """Shows the notes."""

    frame = Tabs
    send = Part("button", "Send")


class Send(Interaction):
    """Sends the note."""

    on = Notes
    touches = (Notes.send,)
    sends = Call(SendNote)

    def result(self) -> Shows:
        return Shows(Notes.send)


class Ask(Screen):
    """Asks who the person is."""

    name = Part("textbox", "Name")


class SayWho(Interaction):
    """Says who the person is."""

    on = Ask
    touches = (Ask.name,)
    sends = Call(SendNote)

    def result(self) -> Shows:
        return Shows(Ask.name)


class Diary(Screen):
    """Shows a person their own days."""

    others_see = Ask
    title = Part("heading", "Diary")


class Desk(Calls):
    """The calls of a book whose service lists news no caller should get when a test says so."""

    def __init__(self, held: Any = None) -> None:
        self.book: Any = SimpleNamespace(vendor=False, service=SimpleNamespace(entries=()), entry=lambda _: SimpleNamespace(address="api"),
                                         of=lambda kind: [each for each in (SayWho, ReadStory, ListWriters) if issubclass(each, kind)])
        outcomes = SimpleNamespace(asks=lambda _: [])
        library = SimpleNamespace(home=lambda _: self.book, find=lambda of: of, asked=lambda call: call.operation)
        stack = SimpleNamespace(at=lambda _: "http://api.test", addresses=lambda: {"api": "http://api.test"}, answering=list, forwards={})
        player: Any = SimpleNamespace(library=library, stack=stack, asked=lambda *_: None, judge=SimpleNamespace(outcomes=outcomes, hold=held))
        super().__init__(player)


def test_the_calls_a_shell_makes_and_the_one_an_action_sends_are_stated() -> None:
    desk = Desk()
    asked = [("GET", "http://api.test/news"), ("POST", "http://api.test/notes"), ("GET", "http://api.test/ads")]

    assert [url for _, _, url in desk.undeclared(asked, [Notes, Send], desk.book)] == ["http://api.test/ads"]


def test_the_call_that_signs_a_person_in_before_a_screen_is_stated() -> None:
    desk = Desk()
    asked = [("POST", "http://api.test/notes"), ("GET", "http://api.test/ads")]

    assert [url for _, _, url in desk.undeclared(asked, [Diary], desk.book)] == ["http://api.test/ads"]


class ShyTabs(Tabs):
    """The tabs, which keep what they had when the news do not answer."""

    reads = (From(ListNews, Unreachable, collapse={"asked": (200, Unreachable)}),)


class Board(Screen):
    """Shows the board."""

    frame = ShyTabs


def test_a_call_whose_every_answer_leaves_the_page_as_it_is_is_stated() -> None:
    desk = Desk()
    asked = [("GET", "http://api.test/news"), ("GET", "http://api.test/ads")]

    assert [url for _, _, url in desk.undeclared(asked, [Board], desk.book)] == ["http://api.test/ads"]


@pytest.mark.parametrize("shown", [Notes, Board])
def test_a_wrong_answer_to_a_call_of_the_shell_fails_the_screen_it_stands_around(shown: type[Screen]) -> None:
    def held(of: Any, *_: Any, **__: Any) -> View:
        raise Mismatch(f"{of.__name__} answers 200", "answered 500")

    answer = SimpleNamespace(url="http://api.test/news", status=500, headers={}, all_headers=dict, text=lambda: "[]", request=SimpleNamespace(method="GET"))
    account: Any = SimpleNamespace()

    with pytest.raises(Mismatch, match="ListNews answers 200"):
        Desk(held).shell([answer], shown, account)


class ReadNote(Endpoint):
    """Reads one note."""

    route = "GET /notes/{note_id}"
    takes = {"note_id": Field(str)}


def test_a_call_a_shell_reads_is_held_to_what_its_operation_requires() -> None:
    class Shell(Frame):
        """The shell."""

        reads = (From(ReadNote),)

    library: Any = SimpleNamespace(find=lambda of: of, home=lambda _: None)
    book: Any = SimpleNamespace(elements={"Shell": Shell})
    reader: Any = SimpleNamespace()

    assert list(cross_book_calls(library, book, reader)) == ["Shell.reads calls ReadNote and omits required sends: note_id"]


def test_a_call_a_page_makes_is_held_with_the_headers_it_was_answered_with() -> None:
    held: list[Said] = []
    player: Any = SimpleNamespace(
        library=SimpleNamespace(),
        asked=lambda *_: None,
        judge=SimpleNamespace(hold=lambda _of, _asked, said, **_: held.append(said)))
    answer = SimpleNamespace(status=200, headers={}, all_headers=lambda: {"set-cookie": "a=b"}, text=lambda: "[]", request=SimpleNamespace(method="GET"))

    Calls(player)._held(ListNews, answer, "/news", Account(Actor("reader", about="Somebody who reads."), None))

    assert held[0].beside == {"set-cookie": "a=b"}


def test_a_request_belongs_to_the_route_that_spells_it_out() -> None:
    desk = Desk()

    assert desk.reached(ReadStory, "GET", "http://api.test/news/7") == "/news/7"
    assert desk.reached(ListWriters, "GET", "http://api.test/news/writers") == "/news/writers"
    assert desk.reached(ReadStory, "GET", "http://api.test/news/writers") is None


def test_a_call_to_a_vendor_nobody_starts_is_stated_by_the_address_it_has_on_the_web() -> None:
    desk = Desk()
    desk.book.entry = lambda _: SimpleNamespace(address="https://ads.example.com")
    desk.player.stack = Stack(Path("stack.yml"), {}, Path("copies"))
    asked = [("GET", "https://ads.example.com/news"), ("GET", "https://ads.example.com/ads"), ("GET", "http://api.test/news")]

    assert [url for _, _, url in desk.undeclared(asked, [Notes], desk.book)] == ["https://ads.example.com/ads", "http://api.test/news"]
