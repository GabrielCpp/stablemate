"""What an answer carries beside the answer itself: a value drawn for each call, and a line in a log."""

import dataclasses
import uuid

import pytest

from layered_breaks import BOOKS
from layered_crud_app import CrudApp
from ostler import words
from ostler.layered import checking
from ostler.layered.play.session import Session

CRUD = BOOKS / "crud"


class Request(words.Record):
    """One call."""

    id = words.Field(str, drawn="uuid 4")


class NamingApp(CrudApp):
    def __init__(self, name):
        super().__init__()
        self.name = name

    def call(self, method, path, headers, body):
        came = super().call(method, path, headers, body)
        return dataclasses.replace(came, headers={**came.headers, "x-request-id": self.name()})


def played(app, book):
    return Session(book, CRUD, app).play()


@pytest.mark.parametrize(("name", "entries"), [(lambda: str(uuid.uuid4()), set()), (lambda: "7", {"GetNote", "GetNotes"})])
def test_a_header_drawn_for_each_call_is_judged_by_its_form(name, entries):
    book = checking.opened(CRUD)

    class EveryCall(words.Around):
        """Names each call."""

        entries = "all"
        on = words.call
        adds = words.Shows(words.call, header={"x-request-id": Request.id})

    came = played(NamingApp(name), {**book, "EveryCall": EveryCall})

    assert came.unsaid == {}
    assert entries <= {each.entry for each in came.findings} and bool(came.findings) == bool(entries)


@pytest.mark.parametrize(("status", "entries"), [(404, set()), (410, {"GetNote"})])
def test_a_line_in_the_log_of_a_server_leaves_its_answer_judged(status, entries):
    book = checking.opened(CRUD)
    gone = book["NoNote"]
    told = words.Shows(words.call, status=status, body={"error": words.Exact("no such note")})
    book["GetNote"].answers = {**book["GetNote"].answers, gone: (told, words.Shows(words.command, err=words.Exact("nothing there")))}

    came = played(CrudApp(), book)

    assert list(came.unsaid) == ["err on command, beside the answer of a call"]
    assert {each.entry for each in came.findings} == entries


def test_an_answer_the_book_only_assumes_is_told_and_not_judged():
    book = checking.opened(CRUD)
    told = words.Shows(words.call, status=words.assumed("nobody asked"))
    book["GetNote"].answers = {**book["GetNote"].answers, book["NoNote"]: told}

    came = played(CrudApp(), book)

    assert came.findings == []
    assert any("only assumes" in each for each in came.unsaid)
