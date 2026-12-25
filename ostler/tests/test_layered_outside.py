import threading

import pytest

from layered_breaks import BOOKS
from layered_notes_app import NotesApp
from ostler.layered import checking
from ostler.layered.play.outside import Outside
from ostler.layered.play.session import Session
from ostler.standin.told import ToldStandIn

NOTES = BOOKS / "notes"


@pytest.fixture
def played():
    server = ToldStandIn(("127.0.0.1", 0))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}"

    def play(broken="", places=("Auth0", "Flags")):
        outside = Outside(address, places) if places else None
        return Session(checking.opened(NOTES), NOTES, NotesApp(address, broken), {}, outside).play()

    yield play
    server.shutdown()
    server.server_close()


def test_an_app_that_asks_other_companies_as_its_book_says_is_green(played):
    came = played()

    assert [(each.entry, each.step, each.differences) for each in came.findings] == []
    assert [*came.unsaid] == ["DeleteNote: ArchiveFlag when it answers None, which the stand-in cannot give"]
    assert came.never == []


@pytest.mark.parametrize(("broken", "says"), [
    ("trusts", "does not send AskWho"), ("scheme", "AskWho header"), ("tells", "x-notes"), ("twice", "says no such move"),
    ("breaks", "status"), ("flag", "status"), ("store", "status"), ("cached", "cache-control"), ("keeps", "status"),
])
def test_one_thing_done_otherwise_with_another_company_is_found(played, broken, says):
    found = [each.text for finding in played(broken).findings for each in finding.differences]

    assert any(says in text for text in found), found


def test_a_header_a_place_lets_differ_may_differ(played, monkeypatch):
    opened = checking.opened

    def freed(folder):
        book = opened(folder)
        book["Auth0"].free = {"Authorization": "the company reads only the token in it"}
        return book

    monkeypatch.setattr(checking, "opened", freed)
    assert not [each for each in played("scheme").findings if "AskWho header" in str(each.differences)]


def test_a_company_no_service_stands_in_for_is_told_and_never_guessed(played):
    came = played(places=("Flags",))

    assert any("Auth0, which no service of the stack stands in for" in each for each in came.unsaid)
