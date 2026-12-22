"""A list a typed book gives is held to the records the play made, as a person reading it would hold it."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ostler.servicebook import Actor
from ostler.servicebook.judging import Account, Judge
from ostler.servicebook.loading import Library
from ostler.servicebook.outcomes import REPLY
from ostler.servicebook.values import Asked, Mismatch, View
from ostler.servicebook.wire import Said

ANN, BO = Account(Actor("ann"), "a"), Account(Actor("bo"), "b")
FILES = {
    "shared/__init__.py": "format = 1\n",
    "desk/service.py": (
        "from ostler.servicebook import Entry, Service\n"
        "api = Entry('api', 'http', address='desk')\n"
        "service = Service('desk', format=1, about='Keeps notes.', app='desk', entries=(api,))\n"
    ),
    "desk/notes.py": (
        "from __future__ import annotations\n"
        "from datetime import datetime\n"
        "from enum import StrEnum\n"
        "from ostler.servicebook import Action, Answer, Endpoint, Field, From, Gives, Listed, Opaque, Record, Resource, State, Writes\n\n"
        "class Table(Resource):\n    kind = 'table'\n\n"
        "class Note(Record):\n"
        "    id = Field(str, least=1)\n"
        "    board = Field(str, least=1)\n"
        "    detail = Field(str)\n"
        "    keptAt = Opaque(datetime)\n\n"
        "class Notes(State[Note, Table]):\n"
        "    class Value(StrEnum):\n        ABSENT = 'absent'\n        KEPT = 'kept'\n\n"
        "class Kept(Gives):\n    pass\n\n"
        "class Keep(Action):\n"
        "    def result(self) -> tuple[Kept, Writes]:\n"
        "        return Kept(), Writes(Notes, 'kept')\n\n"
        "class NoteKept(Answer, code=201):\n    id: str\n    keptAt: datetime\n\n"
        "class KeepNote(Endpoint):\n"
        "    route = 'POST /notes'\n"
        "    takes = {'board': Note.board}\n"
        "    keep: Kept = From(Keep)\n\n"
        "    def result(self) -> NoteKept:\n"
        "        match self.keep:\n"
        "            case Kept():\n"
        "                return NoteKept(id=Note.id, keptAt=Note.keptAt)\n\n"
        "class NotesListed(Answer, code=200):\n    notes: Listed\n    detail: bool\n\n"
        "class ReadNotes(Endpoint):\n"
        "    route = 'GET /notes'\n"
        "    takes = {'board': Field(str, required=False), 'words': Field(str, required=False)}\n\n"
        "    def result(self) -> NotesListed:\n"
        "        return NotesListed(notes=Listed(Note, Notes, most=3, newest_first=True), detail=False)\n"
        "\nclass Several(Answer, code=200, shape=Listed(Note, Notes)):\n    pass\n\n"
        "class Nothing(Answer, code=200, shape='[]'):\n    pass\n\n"
        "class Shelf(State[Note, Table]):\n"
        "    class Value(StrEnum):\n        KEPT = 'kept'\n        ABSENT = 'absent'\n\n"
        "class ReadShelf(Endpoint):\n"
        "    route = 'GET /shelf'\n"
        "    kept: Shelf.Value = From(Shelf)\n\n"
        "    def result(self) -> Several | Nothing:\n"
        "        return Several() if self.kept == 'kept' else Nothing()\n"
    ),
}


class Desk:
    """A play over notes that says what the app answered, so a test plants the answer a bug gives."""

    def __init__(self, root: Path) -> None:
        for name, body in FILES.items():
            path = root / "services/listed" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        library = Library(root)
        self.book = library.book("services.listed.desk").elements
        self.judge = Judge(library, lambda *_, **__: View(None, ""))

    def keep(self, *minutes: int, board: str = "home", by: Account = ANN) -> None:
        for minute in minutes:
            body = {"id": f"n{minute}", "keptAt": at(minute)}
            self.judge.hold(self.book["KeepNote"], Asked(by, {"board": board}), Said(201, "{}", body), strict=True)

    def read(self, *minutes: int, by: Account = ANN, **sent: Any) -> None:
        body = {"notes": [{"id": f"n{each}", "board": "home", "keptAt": at(each)} for each in minutes]}
        self.judge.hold(self.book["ReadNotes"], Asked(by, sent), Said(200, "{}", body), strict=True)


def at(minute: int) -> str:
    return f"2026-12-18T12:{minute:02d}:00+00:00"


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def test_a_list_that_holds_every_record_newest_first_passes(desk: Desk) -> None:
    desk.keep(1, 2)
    desk.read(2, 1)


def test_a_list_that_lost_a_record_is_refused(desk: Desk) -> None:
    desk.keep(1, 2)
    with pytest.raises(Mismatch, match="without it"):
        desk.read(2)


def test_a_full_list_leaves_out_the_oldest_record_only(desk: Desk) -> None:
    desk.keep(1, 2, 3, 4)
    desk.read(4, 3, 2)
    with pytest.raises(Mismatch, match="without it"):
        desk.read(3, 2, 1)


def test_a_list_said_to_be_newest_first_is_refused_oldest_first(desk: Desk) -> None:
    with pytest.raises(Mismatch, match="newest first"):
        desk.read(1, 2)


def test_a_filter_leaves_out_the_records_it_does_not_match(desk: Desk) -> None:
    desk.keep(1)
    desk.keep(2, board="work")
    desk.read(1, board="home")
    with pytest.raises(Mismatch, match="without it"):
        desk.read(board="home")


def test_a_filter_the_record_has_no_field_for_may_leave_out_any_record(desk: Desk) -> None:
    desk.keep(1)
    desk.read(words="milk")


def test_a_record_another_person_made_may_stay_out_of_the_list(desk: Desk) -> None:
    desk.keep(1, by=BO)
    desk.read()


def test_a_record_another_person_made_is_known_once_the_list_shows_it(desk: Desk) -> None:
    desk.keep(1, by=BO)
    desk.judge.expect(SimpleNamespace(within="10 seconds"), desk.judge.records.held)
    desk.read(1)
    assert not desk.judge.waiting
    with pytest.raises(Mismatch, match="without it"):
        desk.read()


@pytest.mark.parametrize(("body", "reply"), [([], "Nothing"), ([{"id": "n1", "board": "home", "detail": "", "keptAt": at(1)}], "Several")])
def test_an_empty_list_is_the_empty_reply_even_where_a_list_of_records_would_fit(desk: Desk, body: list[Any], reply: str) -> None:
    met = desk.judge.outcomes.hold(desk.book["ReadShelf"], Asked(ANN, {}), Said(200, json.dumps(body), body), overheard=True)
    assert met.view.met["ReadShelf", REPLY] >= {reply}
