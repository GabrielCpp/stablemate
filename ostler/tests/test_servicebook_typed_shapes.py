"""An answer written as a whole shape teaches the play the record it made, as an answer with fields does."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from ostler.servicebook import Actor, Answer
from ostler.servicebook.judging import Account, Judge
from ostler.servicebook.loading import Library
from ostler.servicebook.values import Asked, View
from ostler.servicebook.wire import Said

FILES = {
    "shared/__init__.py": "format = 1\n",
    "desk/service.py": (
        "from ostler.servicebook import Entry, Service\n"
        "api = Entry('api', 'http', address='desk')\n"
        "service = Service('desk', format=1, about='Keeps notes.', app='desk', entries=(api,))\n"
    ),
    "desk/notes.py": (
        "from __future__ import annotations\n"
        "from enum import StrEnum\n"
        "from ostler.servicebook import Action, Answer, Endpoint, Field, From, Gives, Opaque, Record, Resource, State, Writes\n\n"
        "class Table(Resource):\n    kind = 'table'\n\n"
        "class Note(Record):\n"
        "    id = Opaque(why='the desk counts them')\n"
        "    board = Field(str, least=1)\n\n"
        "class Notes(State[Note, Table]):\n"
        "    class Value(StrEnum):\n        ABSENT = 'absent'\n        KEPT = 'kept'\n\n"
        "class Kept(Gives):\n    pass\n\n"
        "class Keep(Action):\n"
        "    def result(self) -> tuple[Kept, Writes]:\n"
        "        return Kept(), Writes(Notes, 'kept')\n\n"
        "class Flat(Answer, code=201, shape={'id': Note.id, 'board': Note.board}):\n    pass\n\n"
        "class Nested(Answer, code=201, shape={'note': {'id': Note.id, 'board': Note.board}}):\n    pass\n\n"
        "class KeepFlat(Endpoint):\n"
        "    route = 'POST /flat'\n"
        "    takes = {'board': Note.board}\n"
        "    keep: Kept = From(Keep)\n\n"
        "    def result(self) -> Flat:\n"
        "        match self.keep:\n"
        "            case Kept():\n                return Flat()\n\n"
        "class KeepNested(Endpoint):\n"
        "    route = 'POST /nested'\n"
        "    takes = {'board': Note.board}\n"
        "    keep: Kept = From(Keep)\n\n"
        "    def result(self) -> Nested:\n"
        "        match self.keep:\n"
        "            case Kept():\n                return Nested()\n"
    ),
}
NOTE = {"id": "NT-7", "board": "home"}


@pytest.mark.parametrize(("name", "body"), [("KeepFlat", NOTE), ("KeepNested", {"note": NOTE})])
def test_a_record_made_by_a_shaped_answer_keeps_the_id_it_was_given(tmp_path: Path, name: str, body: dict[str, Any]) -> None:
    for file, text in FILES.items():
        path = tmp_path / "services/shaped" / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    library = Library(tmp_path)
    judge = Judge(library, lambda *_, **__: View(None, ""))
    keep = library.book("services.shaped.desk").elements[name]

    view = judge.hold(keep, Asked(Account(Actor("ann"), "a"), {"board": "home"}), Said(201, "{}", body), strict=True)

    assert [each.known() for each in view.made] == [NOTE]


def test_a_body_field_named_like_the_status_leaves_the_status_alone() -> None:
    class CannotSend(Answer, code=502):
        code: str
        message: str

    said = CannotSend(code="mail_refused", message="not sent")

    assert said.code == 502
    assert said.fields == {"code": "mail_refused", "message": "not sent"}
    assert said.message == "not sent"
