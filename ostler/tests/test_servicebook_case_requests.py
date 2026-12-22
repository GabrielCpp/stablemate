"""Each case of a typed operation is asked with its own request, and passes only on its own answer."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest
from servicebook_desk import DeskStack, lay_typed, probes_of

from ostler.servicebook import words
from ostler.servicebook.case_play import play_layered_operations
from ostler.servicebook.judging import Account, Failed
from ostler.servicebook.loading import Library
from ostler.servicebook.play import Player
from ostler.servicebook.report import Report
from ostler.servicebook.stack import Part
from ostler.servicebook.values import Mismatch
from ostler.servicebook.wire import Said

MODULE = "services.casework.desk"
FILES = {
    "shared/__init__.py": "format = 1\n",
    "desk/service.py": (
        "from ostler.servicebook import Entry, Service\n"
        "api = Entry('api', 'http', address='desk')\n"
        "program = Entry('program', 'command', address='desk')\n"
        "service = Service('desk', format=1, about='Keeps notes.', app='desk', entries=(api, program))\n"
    ),
    "desk/notes.py": (
        "from __future__ import annotations\n"
        "from enum import StrEnum\n"
        "from ostler.servicebook import Action, Actor, Answer, Command, Endpoint, Field, From, Gives, OneOf, Record, Resource, Setting, State, Writes, secret\n\n"
        "class Table(Resource):\n    kind = 'table'\n\n"
        "class Note(Record):\n    id = Field(str, least=1)\n\n"
        "class Notes(State[Note, Table]):\n"
        "    class Value(StrEnum):\n        ABSENT = 'absent'\n        KEPT = 'kept'\n\n"
        "class Queued(Gives):\n    pass\n\n"
        "class Kept(Gives):\n    pass\n\n"
        "class Unknown(Gives):\n    pass\n\n"
        "class File(Action):\n"
        "    pace = OneOf('calm', 'urgent', 'a pace nobody knows')\n\n"
        "    def result(self) -> Queued | Unknown | tuple[Kept, Writes]:\n"
        "        if self.pace == 'a pace nobody knows':\n            return Unknown()\n"
        "        return Queued() if self.pace == 'urgent' else (Kept(), Writes(Notes, 'kept'))\n\n"
        "class NoteQueued(Answer, code=202):\n    pass\n\n"
        "class NoSuchPace(Answer, code=422):\n    pass\n\n"
        "class NoteKept(Answer, code=201):\n    pass\n\n"
        "class AddNote(Endpoint):\n"
        "    route = 'POST /notes'\n"
        "    takes = {'pace': File.pace}\n"
        "    filed: Queued | Unknown | Kept = From(File)\n\n"
        "    def result(self) -> NoteQueued | NoSuchPace | NoteKept:\n"
        "        match self.filed:\n"
        "            case Queued():\n                return NoteQueued()\n"
        "            case Unknown():\n                return NoSuchPace()\n"
        "            case Kept():\n                return NoteKept()\n\n"
        "class Look(Action):\n"
        "    note = OneOf('a note id', 'not an id')\n"
        "    pace = OneOf('calm', 'urgent')\n\n"
        "    def result(self) -> Queued | Unknown | Kept:\n"
        "        if self.note == 'not an id':\n            return Unknown()\n"
        "        return Queued() if self.pace == 'urgent' else Kept()\n\n"
        "class ReadNote(Endpoint):\n"
        "    route = 'GET /notes/{noteId}'\n"
        "    takes = {'noteId': Look.note, 'pace': Look.pace}\n"
        "    seen: Queued | Unknown | Kept = From(Look)\n\n"
        "    def result(self) -> NoteQueued | NoSuchPace | NoteKept:\n"
        "        match self.seen:\n"
        "            case Queued():\n                return NoteQueued()\n"
        "            case Unknown():\n                return NoSuchPace()\n"
        "            case Kept():\n                return NoteKept()\n\n"
        "class None_(Answer, code=204):\n    pass\n\n"
        "class Some(Answer, code=200):\n    pass\n\n"
        "class ReadAny(Action):\n"
        "    kept: Notes.Value = From(Notes)\n\n"
        "    def result(self) -> Queued | Kept:\n"
        "        return Kept() if self.kept == Notes.Value.KEPT else Queued()\n\n"
        "class CountNotes(Endpoint):\n"
        "    route = 'GET /notes'\n"
        "    read: Queued | Kept = From(ReadAny)\n\n"
        "    def result(self) -> None_ | Some:\n"
        "        match self.read:\n"
        "            case Queued():\n                return None_()\n"
        "            case Kept():\n                return Some()\n\n"
        "class NotesFound(Answer, code=200):\n    pass\n\n"
        "class NoWords(Answer, code=400):\n    pass\n\n"
        "class FindNotes(Endpoint):\n"
        "    route = 'GET /found'\n"
        "    words = Field(str, required=False, least=1)\n"
        "    takes = {'words': words}\n\n"
        "    def result(self) -> NotesFound | NoWords:\n"
        "        return NotesFound() if self.words == 'given' else NoWords()\n\n"
        "class Printed(Answer, code=0):\n    pass\n\n"
        "class AtDesk(Answer, code=0, shape='at the desk'):\n    pass\n\n"
        "class NoDesk(Answer, code=1):\n    pass\n\n"
        "class PrintNotes(Command):\n"
        "    typed = 'notes print'\n"
        "    desk = Setting('DESK', default='front', code='notes.py::desk')\n\n"
        "    def result(self) -> AtDesk | Printed | NoDesk:\n"
        "        if self.desk == 'empty':\n            return NoDesk()\n"
        "        return AtDesk() if self.desk == 'given' else Printed()\n\n"
        "class SendNotes(Command):\n"
        "    typed = 'notes send'\n"
        "    token = Setting('TOKEN', OneOf('a token', alone='the environment holds it'), code='notes.py::token')\n\n"
        "    def result(self) -> Printed | NoDesk:\n"
        "        return Printed() if self.token == 'a token' else NoDesk()\n\n"
        "clerk = Actor('clerk', about='Somebody who keeps notes.', signs_in=secret())\n\n"
        "class SignNotes(Command):\n"
        "    typed = 'notes sign'\n"
        "    token = Setting('TOKEN', OneOf('a token', of=clerk), code='notes.py::token')\n\n"
        "    def result(self) -> Printed | NoDesk:\n"
        "        return Printed() if self.token == 'a token' else NoDesk()\n"
    ),
}


class AppPlayer(Player):
    """A player whose app is a function, so a test plants the bug it wants caught."""

    def __init__(self, library: Library, root: Path, app: Callable[[Mapping[str, Any]], int]) -> None:
        super().__init__(library, DeskStack(root / "stack.yml", {}, root, {"desk": Part("desk", "", "", "desk")}), Report(MODULE, "local", lambda _: None))
        self.app, self.sent = app, list[dict[str, Any]]()

    def send(self, of: Any, account: Account | None, sent: Mapping[str, Any]) -> Said:
        self.sent.append(dict(sent))
        return Said(self.app(sent), "", None)


def played(root: Path, name: str, app: Callable[[Mapping[str, Any]], int], files: Mapping[str, str] = FILES) -> AppPlayer:
    player = AppPlayer(lay_typed(root, "casework", files), root, app)
    play_layered_operations(probes_of(player, MODULE, only=(name,)))
    return player


def test_each_case_is_asked_with_the_value_it_names(tmp_path: Path) -> None:
    player = played(tmp_path, "AddNote", lambda sent: 202 if sent["pace"] == "urgent" else 201)

    assert {each["pace"] for each in player.sent} == {"calm", "urgent"}
    assert player.report.findings == []


def test_an_app_that_ignores_what_a_case_sends_is_a_finding(tmp_path: Path) -> None:
    player = played(tmp_path, "AddNote", lambda _: 201)

    assert [each.element for each in player.report.findings] == ["AddNote"]


def test_a_case_whose_value_nobody_can_send_is_named_and_not_counted(tmp_path: Path) -> None:
    player = played(tmp_path, "AddNote", lambda sent: 202 if sent["pace"] == "urgent" else 201)

    assert player.report.counts["boxes"] == [2, 2]
    assert any("a pace nobody knows" in note for note in player.report.notes), player.report.notes


def test_an_app_that_refuses_a_request_the_play_left_incomplete_is_a_note(tmp_path: Path) -> None:
    player = played(tmp_path, "ReadNote", lambda _: 400)

    assert player.report.findings == []
    assert "boxes" not in player.report.counts or player.report.counts["boxes"][0] == 0
    assert any("no value to send for noteId" in note for note in player.report.notes), player.report.notes


def test_an_app_that_accepts_an_incomplete_request_with_the_wrong_answer_is_a_finding(tmp_path: Path) -> None:
    player = played(tmp_path, "ReadNote", lambda _: 201)

    assert [each.element for each in player.report.findings] == ["ReadNote"]


def test_an_app_that_refuses_a_complete_request_is_a_finding(tmp_path: Path) -> None:
    player = played(tmp_path, "AddNote", lambda _: 400)

    assert {each.element for each in player.report.findings} == {"AddNote"}


def test_a_case_whose_state_never_came_is_not_counted_as_played(tmp_path: Path) -> None:
    player = played(tmp_path, "CountNotes", lambda _: 204)

    assert player.report.counts["boxes"] == [1, 1]
    assert any("never in the state" in note for note in player.report.notes), player.report.notes


def test_a_value_a_caller_may_leave_out_is_sent_when_the_case_gives_it(tmp_path: Path) -> None:
    player = played(tmp_path, "FindNotes", lambda sent: 200 if sent["words"] else 400)

    assert any(each["words"] for each in player.sent), player.sent
    assert player.report.findings == []


def test_a_setting_the_stack_leaves_out_is_given_its_own_default(tmp_path: Path) -> None:
    player = played(tmp_path, "PrintNotes", lambda sent: 1 if sent["DESK"] == "" else 0)

    assert {each["DESK"] for each in player.sent} == {None, "", "front"}


def test_a_setting_the_stack_cannot_give_leaves_out_its_own_case_and_no_other(tmp_path: Path) -> None:
    player = played(tmp_path, "SendNotes", lambda _: 1)

    assert {each["TOKEN"] for each in player.sent} == {None}
    assert player.report.findings == []
    assert "SendNotes: 1 case not played: nothing in the stack gives TOKEN, which SendNotes needs" in player.report.notes


def test_a_setting_that_names_a_person_is_given_what_their_sign_in_gives(tmp_path: Path) -> None:
    player = played(tmp_path, "SignNotes", lambda sent: 0 if sent["TOKEN"] else 1)

    clerk = player.library.book(MODULE).having(words.Actor)[0]
    assert {each["TOKEN"] for each in player.sent} == {player.account(clerk).proof, None}
    assert player.report.findings == []
    assert player.report.counts["boxes"] == [2, 2]


FIXTURE = (
    "from ostler.servicebook import fixture\n"
    "from services.casework.desk.notes import AddNote, Note\n\n"
    "@fixture(Note)\ndef new_note():\n    yield AddNote.by(None, pace='calm')\n"
)


def test_a_record_that_never_arrives_is_a_finding_and_the_play_goes_on(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def never(_: Player) -> None:
        raise Failed("Note", "told of by a message", Mismatch("shows it within 10 seconds", "never showed it"), "")

    monkeypatch.setattr(Player, "make", lambda *_: None)
    monkeypatch.setattr(Player, "arrive", never)
    player = played(tmp_path, "CountNotes", lambda _: 204, {**FILES, "desk/proving/fixtures.py": FIXTURE})

    assert ["never showed it" in str(each) for each in player.report.findings] == [True]
