"""Each case of a typed operation is asked with its own request, and passes only on its own answer."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from servicebook_desk import DeskStack, lay_typed, probes_of

from ostler.servicebook.case_play import play_layered_operations
from ostler.servicebook.judging import Account
from ostler.servicebook.loading import Library
from ostler.servicebook.play import Player
from ostler.servicebook.report import Report
from ostler.servicebook.wire import Said

MODULE = "services.casework.desk"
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
        "from ostler.servicebook import Action, Answer, Endpoint, Field, From, Gives, OneOf, Record, Resource, State, Writes\n\n"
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
        "            case Kept():\n                return Some()\n"
    ),
}


class AppPlayer(Player):
    """A player whose app is a function, so a test plants the bug it wants caught."""

    def __init__(self, library: Library, root: Path, app: Callable[[Mapping[str, Any]], int]) -> None:
        super().__init__(library, DeskStack(root / "stack.yml", {}, root), Report(MODULE, "local", lambda _: None))
        self.app, self.sent = app, list[dict[str, Any]]()

    def send(self, of: Any, account: Account | None, sent: Mapping[str, Any]) -> Said:
        self.sent.append(dict(sent))
        return Said(self.app(sent), "", None)


def played(root: Path, name: str, app: Callable[[Mapping[str, Any]], int]) -> AppPlayer:
    player = AppPlayer(lay_typed(root, "casework", FILES), root, app)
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


def test_a_case_whose_state_never_came_is_not_counted_as_played(tmp_path: Path) -> None:
    player = played(tmp_path, "CountNotes", lambda _: 204)

    assert player.report.counts["boxes"] == [1, 1]
    assert any("never in the state" in note for note in player.report.notes), player.report.notes
