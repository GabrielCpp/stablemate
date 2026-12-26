"""A small service and its book in the new form, for tests that check, read and play one."""

from __future__ import annotations

import importlib
import json
import sys
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from textwrap import dedent
from typing import Any

from ostler.servicebook.loading import Library
from ostler.servicebook.pages import Pages
from ostler.servicebook.play import Player
from ostler.servicebook.probes import Probes
from ostler.servicebook.stack import Ran, Stack, read_stack

LOOPBACK = "http://127.0.0.1:{}"
MODULE = "services.desk.notes"
BOOK = {
    "service.py": """
        from ostler.book import Entry, Service

        service = Service("notes", about="Keeps short notes.", app="app",
                          entries=(Entry("api", "http", address="notes"),))
        """,
    "model.py": """
        from ostler.book import Actor, Field, Record

        writer = Actor("writer")

        class Note(Record):
            \"\"\"Something somebody wants to remember.\"\"\"
            id = Field(str, least=1)
            text = Field(str, least=1, most=12)
            read_by = "ListNotes"
        """,
    "notes.py": """
        from ostler.book import Action, Answer, Endpoint, Journey, Listed, Rule
        from .model import Note, writer

        class NoText(Rule):
            \"\"\"The note says nothing.\"\"\"
            message = "text is required"
            source = "app/notes.py::add"
            def broken(self, records, asked) -> bool:
                return not asked.text

        class KeepNote(Action):
            \"\"\"Keeps one more note.\"\"\"
            takes = {"text": Note.text}
            rules = (NoText,)
            source = "app/notes.py::add"
            def change(self, records, asked):
                return records.add(Note, text=asked.text)

        class AddNote(Endpoint):
            \"\"\"Adds a note, and gives it back with its id.\"\"\"
            route = "POST /notes"
            by = writer
            does = KeepNote
            answers = (Answer(201, Note), Answer(400, refuses=NoText))
            source = "app/notes.py::add"

        class ListNotes(Endpoint):
            \"\"\"Lists every note.\"\"\"
            route = "GET /notes"
            by = writer
            answers = (Answer(200, {"notes": Listed(Note)}),)
            source = "app/notes.py::listed"

        class RememberSomething(Journey):
            \"\"\"A writer adds a note and finds it again.\"\"\"
            def steps(self):
                note = yield AddNote.by(writer, text="buy milk")
                read = yield ListNotes.by(writer)
                assert note.id in [each.id for each in read.notes]
        """,
    "decisions/a-note-is-short.md": """
        story: none
        date: 2026-12-16
        elements: AddNote

        A note has at most twelve letters, because it is read on a watch.
        """,
}
STACK = """
services:
  notes:
    about: the service itself
    address: notes
"""
APP = '''
def add(text):
    return check(text)


def check(text):
    return text


def listed():
    return []
'''


def lay(root: Path, files: Mapping[str, str] = BOOK) -> Path:
    folder = root / "services" / "desk" / "notes"
    for name, text in files.items():
        file = folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(dedent(text).lstrip("\n"), encoding="utf-8")
    stack = root / "services" / "desk" / "stack" / "stack.yml"
    stack.parent.mkdir(parents=True, exist_ok=True)
    stack.write_text(STACK, encoding="utf-8")
    return folder


def lay_typed(root: Path, repository: str, files: Mapping[str, str]) -> Library:
    for name, body in files.items():
        path = root / "services" / repository / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return Library(root)


def probes_of(player: Player, module: str, *, only: tuple[str, ...] = ()) -> Probes:
    return Probes(player, Pages(player), player.library.book(module), only=only)


@contextmanager
def alone() -> Iterator[None]:
    """Reads a book with nothing of an earlier one left in the interpreter, and leaves nothing of its own."""
    paths, finders = list(sys.path), list(sys.meta_path)
    held = {name: module for name, module in sys.modules.items() if name.partition(".")[0] == "services"}
    for name in held:
        del sys.modules[name]
    sys.path[:] = [entry for entry in paths if not Path(entry, "services").is_dir()]
    importlib.invalidate_caches()
    try:
        yield
    finally:
        sys.path[:], sys.meta_path[:] = paths, finders
        for name in [name for name in sys.modules if name.partition(".")[0] == "services"]:
            del sys.modules[name]
        sys.modules.update(held)


@dataclass
class Notes:
    """The service. A test sets one of its fields to make it differ from the book."""

    kept: list[dict[str, str]] = field(default_factory=list)
    refusal: int = 400
    loses: bool = False
    hoards: bool = False
    most: int = 12
    extra: dict[str, str] = field(default_factory=dict)
    headers: list[dict[str, str]] = field(default_factory=list)

    def add(self, sent: dict[str, Any]) -> tuple[int, Any]:
        text = str(sent.get("text") or "")
        if not text:
            return self.refusal, "text is required"
        if len(text) > self.most:
            return 400, "text is too long"
        note = {"id": f"n-{len(self.kept)}", "text": text, **self.extra}
        if not self.loses:
            self.kept.append(note)
        return 201, note

    def remove(self, id: str) -> int:
        if not self.hoards:
            self.kept[:] = [each for each in self.kept if each["id"] != id]
        return 204


@contextmanager
def served(notes: Notes) -> Iterator[str]:
    class Desk(BaseHTTPRequestHandler):
        def answer(self, code: int, body: Any) -> None:
            told = (body if isinstance(body, str) else json.dumps(body)).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(told)))
            self.end_headers()
            self.wfile.write(told)

        def do_GET(self) -> None:
            self.answer(200, {"notes": notes.kept})

        def do_POST(self) -> None:
            notes.headers.append(dict(self.headers.items()))
            self.answer(*notes.add(json.loads(self.rfile.read(int(self.headers["Content-Length"] or 0)) or b"{}")))

        def do_DELETE(self) -> None:
            id = self.path.removeprefix("/notes").strip("/")
            self.answer(notes.remove(id) if id else 501, "")

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Desk)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield LOOPBACK.format(server.server_port)
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


class DeskStack(Stack):
    """The stack of the desk, with the service in this process and no container."""

    address = ""
    container_printed = ""
    kept_secret: dict[str, str] = {}
    asked: tuple[dict[str, Any], ...] = ()
    ran: dict[tuple[str, ...], Ran]

    def addresses(self) -> dict[str, str]:
        return {"notes": self.address, "clock": self.address}

    @property
    def secret(self) -> dict[str, str]:
        return self.kept_secret

    def said(self, name: str, *, lines: int = 20) -> str:
        return self.container_printed

    def calls(self, since: int = 0) -> list[dict[str, Any]]:
        return list(self.asked)

    def settings(self, name: str) -> dict[str, str]:
        return {}

    def run(self, name: str, words: Sequence[str], settings: Mapping[str, str], *, text: str = "") -> Ran:
        _ = text
        return self.ran[tuple(words)] if settings.get("NOTES_URL") == self.address else Ran(2, "", "no address")

    def up(self, *, wait_seconds: int = 120, refresh: bool = False) -> None:
        _ = wait_seconds, refresh
        self.ours = True

    def down(self) -> None:
        return


def desk_stack(root: Path, address: str) -> DeskStack:
    read = read_stack(root / "services" / "desk" / "stack" / "stack.yml", {}, root / "copies")
    stack = DeskStack(read.file, {}, read.home, parts=read.parts)
    stack.address = address
    return stack


LAYERED = {
    "service.py": BOOK["service.py"],
    "model.py": BOOK["model.py"],
    "state/notes.py": """
        from ostler.book import InMemory, State
        from ..model import Note

        class StoredNotes(State):
            \"\"\"Every note.\"\"\"
            where = InMemory("the desk")
            each = Note
            permitted = ("absent", "kept")
        """,
    "business/notes.py": """
        from ostler.book import Action, From, Gives, Newest, Text, Writes
        from ..model import Note
        from ..state.notes import StoredNotes

        class KeepNote(Action):
            \"\"\"Keeps one more note.\"\"\"
            text = Text(longest=12, of=Note, alone="the writer types it", code="app/notes.py::add")
            source = "app/notes.py::add"
            def result(text):
                if text == "empty":
                    return Gives("nothing said")
                if text == "too long":
                    return Gives("too much said")
                return Gives("kept", id=Note.id, text=Note.text), Writes(StoredNotes, "kept")

        class DropNote(Action):
            \"\"\"Throws a note away.\"\"\"
            note = From(StoredNotes, code="app/notes.py::add")
            source = "app/notes.py::add"
            def result(note):
                if note == "absent":
                    return Gives("not there")
                return Gives("dropped"), Writes(StoredNotes, "absent")

        class ReadNotes(Action):
            \"\"\"Reads the notes.\"\"\"
            stored = Newest(StoredNotes, "unreachable", most=20, code="app/notes.py::listed")
            source = "app/notes.py::listed"
            def result(stored):
                return Gives("no notes") if stored == "unreachable" else Gives("the notes", notes=stored)
        """,
    "surface/api/notes.py": """
        from ostler.book import Answer, Endpoint, From
        from ...business.notes import DropNote, KeepNote, ReadNotes
        from ...model import Note, writer

        class RemoveNote(Endpoint):
            \"\"\"Throws a note away.\"\"\"
            route = "DELETE /notes/{id}"
            by = writer
            takes = {"id": Note.id}
            dropped = From(DropNote)
            source = "app/notes.py::add"
            def result(dropped):
                if dropped == "not there":
                    return Answer(404)
                return Answer(204)

        class AddNote(Endpoint):
            \"\"\"Adds a note, and gives it back with its id.\"\"\"
            route = "POST /notes"
            by = writer
            takes = {"text": KeepNote.text}
            kept = From(KeepNote)
            source = "app/notes.py::add"
            def result(kept):
                if kept == "nothing said":
                    return Answer(400, "text is required")
                if kept == "too much said":
                    return Answer(400, "text is too long")
                return Answer(201, id=kept.id, text=kept.text)

        class ListNotes(Endpoint):
            \"\"\"Lists every note.\"\"\"
            route = "GET /notes"
            by = writer
            read = From(ReadNotes)
            source = "app/notes.py::listed"
            def result(read):
                return Answer(502, "no notes") if read == "no notes" else Answer(200, notes=read.notes)
        """,
    "proving/journeys.py": """
        from ostler.book import Journey
        from ..model import writer
        from ..surface.api.notes import AddNote, ListNotes, RemoveNote

        class RememberSomething(Journey):
            \"\"\"A writer adds a note and finds it again.\"\"\"
            def steps(self):
                note = yield AddNote.by(writer, text="buy milk")
                read = yield ListNotes.by(writer)
                assert note.id in [each.id for each in read.notes]

        class ThrowAway(Journey):
            \"\"\"A writer removes a note and no longer finds it.\"\"\"
            def steps(self):
                note = yield AddNote.by(writer, text="sell milk")
                yield RemoveNote.by(writer, id=note.id)
                read = yield ListNotes.by(writer)
                assert note.id not in [each.id for each in read.notes]

        class SayNothing(Journey):
            \"\"\"A writer sends an empty note and one that is too long.\"\"\"
            def steps(self):
                yield AddNote.by(writer, text="")
                yield AddNote.by(writer, text="buy milk and bread")
        """,
}
