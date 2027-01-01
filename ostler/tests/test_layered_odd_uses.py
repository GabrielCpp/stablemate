import json
import threading
from dataclasses import replace
from urllib.parse import parse_qsl

import pytest

from layered_breaks import BOOKS, folder, joined, replaced
from layered_crud_app import CrudApp
from layered_lender_app import USAGE, LenderApp
from layered_notes_app import NotesApp
from ostler import words
from ostler.layered import checking
from ostler.layered.play.calling import Came
from ostler.layered.play.outside import Outside
from ostler.layered.play.session import Session
from ostler.standin.told import ToldStandIn


def played(book, app, only=()):
    return Session(checking.opened(book), book, app).play(only)


def told(came):
    return [f"{each.step}: {one.text}" for each in came.findings for one in each.differences]


@pytest.mark.parametrize(("broken", "use", "says"), [
    ("empty", "with no body", "error: the book says"), ("after", "with a word after its body", "status"),
    ("capitals", "with its names in capitals", "status"), ("large", "with a body of 100001 bytes", "status"),
    ("method", "asked with PATCH", "status"), ("origin", "from a page of", "access-control-allow-origin"),
    ("type", "", "header content-type: the book says"),
])
def test_a_call_that_is_read_otherwise_is_found(broken, use, says):
    found = told(played(BOOKS / "crud", CrudApp(broken)))

    assert any(use in each and says in each for each in found), found


def test_a_kind_of_answer_the_book_does_not_say_is_a_gap(tmp_path):
    book = replaced(joined("crud"), '    adds = Shows(call, header={"Content-Type": Exact("application/json")})\n', "")
    folder(book, tmp_path / "book")
    came = played(tmp_path / "book", CrudApp())

    assert not came.green
    assert any("header content-type: the app gives 'application/json', and the book does not say it" in each for each in told(came))


@pytest.fixture
def signed_in():
    server = ToldStandIn(("127.0.0.1", 0))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}"
    yield lambda broken: Session(checking.opened(BOOKS / "notes"), BOOKS / "notes", NotesApp(address, broken), {}, Outside(address, ("Auth0", "Flags"))).play()
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize(("broken", "says"), [("origin", "access-control-allow-origin: is missing"), ("asks", "access-control-allow-methods")])
def test_a_page_of_another_site_that_is_answered_otherwise_is_found(signed_in, broken, says):
    assert any(says in each for each in told(signed_in(broken)))


class Under(CrudApp):
    def call(self, method, path, headers, body):
        if not path.startswith("/api/"):
            path = "/nowhere"
        came = super().call(method, path.removeprefix("/api"), headers, body)
        if "Location" in came.headers:
            came = replace(came, headers={**came.headers, "Location": f"/api{came.headers['Location']}"})
        return came


def test_an_address_said_once_for_all_stands_before_each_call_and_each_link(tmp_path):
    folder(replaced(joined("crud"), 'under = ""', 'under = "/api"'), tmp_path / "book")

    assert played(tmp_path / "book", Under()).findings == []
    assert not played(tmp_path / "book", CrudApp()).green


class Loose(LenderApp):
    """Reads its options in one of the ways the book does not say."""

    def __init__(self, way):
        super().__init__()
        self.way = way

    def command(self, words, text="", settings=None):
        if self.way == "unknown":
            words = [each for each in words if each != "--no-such-option"]
        if self.way == "equals":
            words = [part for each in words for part in (each.split("=", 1) if each.startswith("--") else [each])]
        if self.way == "twice" and words.count("--days") == 2:
            words = [*words[:3], *words[5:]]
        return super().command(words)


@pytest.mark.parametrize(("way", "use"), [("unknown", "with --no-such-option"), ("equals", "with --days="), ("twice", "--days twice")])
def test_a_command_line_that_is_read_otherwise_is_found(way, use):
    assert any(use in each for each in told(played(BOOKS / "lender", Loose(way))))


def test_the_way_options_are_read_is_played_as_the_book_says():
    came = played(BOOKS / "lender", LenderApp())

    assert came.green
    assert LenderApp().command(["lend", "1", "Ana", "--days=3"]) == USAGE


class Pages(CrudApp):
    """The notes with a query, whose first or last value counts."""

    counts = 0

    def call(self, method, path, headers, body):
        path, _, query = path.partition("?")
        given = [value for name, value in parse_qsl(query, keep_blank_values=True) if name == "most"]
        came = super().call(method, path, headers, body)
        if method == "GET" and path == "/notes" and came.code == 200:
            most = given[self.counts] if given else "50"
            return Came(200, came.out[:-1] + f', "most": {json.dumps(most)}}}', headers=came.headers)
        return came


def test_a_name_twice_in_a_query_counts_as_the_book_says(tmp_path):
    book = joined("crud")
    book = replaced(book, 'address = "GET /notes"; open_to = "everyone"\n', 'address = "GET /notes"; open_to = "everyone"\n    takes = {"most": From("query", of=Note.title, starts="50")}\n')
    book = replaced(book, 'body={"notes": [Note]}', 'body={"notes": [Note], "most": Exact("{most}")}')
    book = replaced(book, '    under = ""\n', '    under = ""\n    again = "first"\n')
    folder(book, tmp_path / "book")
    Pages.counts = 0
    first = [each for each in told(played(tmp_path / "book", Pages(), ["GetNotes"])) if "most twice" in each]
    Pages.counts = -1
    last = [each for each in told(played(tmp_path / "book", Pages(), ["GetNotes"])) if "most twice" in each]

    assert first == [] and last != []


def test_an_anything_else_entry_decided_by_a_core_is_unsaid_instead_of_crashing():
    book = checking.opened(BOOKS / "lender")
    other = book["AnythingElse"]
    decided = type("OtherHandled", (words.Result,), {})
    handle = type("HandleOther", (words.Core,), {"results": (decided,), "run": lambda self: decided()})
    if "gives" in vars(other):
        delattr(other, "gives")
    other.runs = handle
    other.answers = {decided: words.Shows(words.command, exit=2)}

    came = Session(book, BOOKS / "lender", LenderApp()).play(only=["LendCommand"])

    assert came.findings == []
    assert any("anything else" in each for each in came.unsaid)
