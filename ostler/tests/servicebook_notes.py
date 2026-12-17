"""A book in three layers, the code it describes, and what reads the tables ostler prints of it."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from servicebook_desk import BOOK, alone, lay

CASES = {
    "service.py": BOOK["service.py"],
    "model.py": """
        from ostler.book import Actor, Resource

        writer = Actor("writer", about="Somebody who writes.")

        class Drawer(Resource):
            \"\"\"Holds the paper.\"\"\"
            kind = "table"
            source = "app/notes.py::newest"
        """,
    "state/notes.py": """
        from ostler.book import Field, InMemory, Record, State
        from ..model import Drawer

        class Note(Record):
            \"\"\"Something somebody wants to remember.\"\"\"
            id = Field(str, least=1)
            read_by = "ListNotes"

        class StoredNotes(State):
            \"\"\"Every note.\"\"\"
            where = Drawer
            each = Note
            permitted = ("absent", "kept")

        class Key(State):
            \"\"\"The key of the drawer, in the keeper's hand.\"\"\"
            where = InMemory("the keeper")
            permitted = ("at hand", "put away")
        """,
    "business/notes.py": """
        from ostler.book import Action, From, Gives, Newest, OneOf, Writes
        from ..state.notes import Key, StoredNotes

        class OpenDoor(Action):
            \"\"\"Opens the drawer, and fetches its key when nobody holds it.\"\"\"
            door = OneOf("open", "shut", alone="the keeper's choice", code="app/notes.py::door")
            key = From(Key, code="app/notes.py::lock")
            source = "app/notes.py::door"
            def result(door, key):
                if door == "shut":
                    return Gives("shut")
                if key == "put away":
                    return Gives("open"), Writes(Key, "at hand")
                return Gives("open")

        class ReadNotes(Action):
            \"\"\"Reads the newest notes.\"\"\"
            drawer = From(OpenDoor)
            stored = Newest(StoredNotes, "unreachable", most=2, code="app/notes.py::listed")
            source = "app/notes.py::answer"
            def result(drawer, stored):
                if drawer == "shut":
                    return drawer
                if stored == "unreachable":
                    return Gives("no notes")
                return Gives("the notes", notes=stored)

        class AddNote(Action):
            \"\"\"Puts a note in the drawer.\"\"\"
            paper = OneOf("at hand", "used up", alone="what the desk has", code="app/notes.py::paper")
            drawer = From(OpenDoor)
            note = From(StoredNotes, code="app/notes.py::add")
            source = "app/notes.py::add"
            def result(paper, drawer, note):
                if paper == "used up":
                    return Gives("nothing to write on")
                if drawer == "shut":
                    return drawer
                if note == "kept":
                    return Gives("there before")
                return Gives("added"), Writes(StoredNotes, "kept")
        """,
    "surface/api/notes.py": """
        from ostler.book import Answer, Endpoint, From, OneOf
        from ...business.notes import AddNote, OpenDoor, ReadNotes
        from ...model import writer

        class ListNotes(Endpoint):
            \"\"\"Lists every note.\"\"\"
            route = "GET /notes"
            by = writer
            takes = {"door": OpenDoor.door}
            read = From(ReadNotes)
            source = "app/notes.py::answer"
            def result(read):
                if read == "shut":
                    return Answer(403, "shut")
                if read == "no notes":
                    return Answer(502, "no notes")
                return Answer(200, notes=read.notes)

        class WriteNote(Endpoint):
            \"\"\"Adds a note.\"\"\"
            route = "POST /notes"
            by = writer
            added = From(AddNote)
            source = "app/notes.py::add"
            def result(added):
                if added == "nothing to write on":
                    return Answer(507, "no paper")
                return Answer(403, "shut") if added == "shut" else Answer(201)

        class Copy(Endpoint):
            \"\"\"Passes the list on, and the last one when the list does not answer.\"\"\"
            route = "GET /copy"
            by = writer
            notes = From(ListNotes, "unreachable", code="app/notes.py::fetch")
            last = OneOf("none", "one", alone="what it read before", code="app/notes.py::remember")
            source = "app/notes.py::fetch"
            def result(notes, last):
                if notes == "unreachable":
                    return Answer(200, "the last list") if last == "one" else Answer(502, "nothing yet")
                return notes
        """,
}
NEXT_DOOR = {
    "../shelf/service.py": BOOK["service.py"].replace('Service("notes"', 'Service("shelf"'),
    "../shelf/surface/api/page.py": """
        from ostler.book import Answer, Endpoint, From
        from ....notes.model import writer
        from ....notes.surface.api.notes import WriteNote

        class AskNextDoor(Endpoint):
            \"\"\"Asks the desk to add a note.\"\"\"
            route = "POST /ask"
            by = writer
            desk = From(WriteNote)
            source = "app/notes.py::fetch"
            def result(desk):
                return Answer(desk.code)
        """,
}
POST_BOX = {
    "../tool/service.py": BOOK["service.py"].replace('Service("notes"', 'Service("tool"'),
    "../tool/business/post.py": """
        from ostler.book import Action, Gives, OneOf, Sends
        from ...notes.surface.api.notes import WriteNote

        class Post(Action):
            \"\"\"Hands a note to the desk.\"\"\"
            stamp = OneOf("there", "missing", alone="the person sticks it", code="app/notes.py::paper")
            source = "app/notes.py::add"
            def result(stamp):
                return (Gives("sent"), Sends(WriteNote)) if stamp == "there" else Gives("kept back")
        """,
    "../tool/surface/cli/post.py": """
        from ostler.book import Answer, Command, From
        from ...business.post import Post

        class PostNote(Command):
            \"\"\"Posts a note from a terminal.\"\"\"
            typed = "post"
            posted = From(Post)
            source = "app/notes.py::add"
            def result(posted):
                return Answer(0 if posted == "sent" else 1)
        """,
}
TASKS = {
    "../tasks/service.py": BOOK["service.py"].replace('Service("notes"', 'Service("tasks"'),
    "../tasks/state/tasks.py": """
        from ostler.book import Field, Opaque, Record, State
        from ...notes.model import Drawer

        class Task(Record):
            \"\"\"Something to do.\"\"\"
            id = Opaque(why="the desk numbers it")
            read_by = "ListTasks"

        class Remark(Record):
            \"\"\"Something said of a task.\"\"\"
            id = Opaque(why="the desk numbers it")
            task = Field(Task)
            read_by = "ReadRemark"

        class StoredTasks(State):
            \"\"\"Every task.\"\"\"
            where = Drawer
            each = Task
            permitted = ("absent", "open", "done")

        class StoredRemarks(State):
            \"\"\"Every remark.\"\"\"
            where = Drawer
            each = Remark
            permitted = ("absent", "kept")
        """,
    "../tasks/business/tasks.py": """
        from ostler.book import Action, From, Gives, Newest, Writes
        from ..state.tasks import StoredRemarks, StoredTasks

        class Add(Action):
            \"\"\"Adds a task.\"\"\"
            task = From(StoredTasks, code="app/notes.py::add")
            source = "app/notes.py::add"
            def result(task):
                return (Gives("added"), Writes(StoredTasks, "open")) if task == "absent" else Gives("there before")

        class End(Action):
            \"\"\"Ends an open task.\"\"\"
            task = From(StoredTasks, code="app/notes.py::add")
            source = "app/notes.py::add"
            def result(task):
                return (Gives("ended"), Writes(StoredTasks, "done")) if task == "open" else Gives("not open")

        class Say(Action):
            \"\"\"Adds a remark to a task.\"\"\"
            remark = From(StoredRemarks, code="app/notes.py::add")
            source = "app/notes.py::add"
            def result(remark):
                return (Gives("said"), Writes(StoredRemarks, "kept")) if remark == "absent" else Gives("said before")

        class Newer(Action):
            \"\"\"Reads the newest tasks.\"\"\"
            tasks = Newest(StoredTasks, most=2, code="app/notes.py::listed")
            source = "app/notes.py::answer"
            def result(tasks):
                return Gives("the tasks", tasks=tasks)
        """,
    "../tasks/surface/api/tasks.py": """
        from ostler.book import Action, Answer, Endpoint, From, Gives
        from ....notes.model import writer
        from ...business.tasks import Add, End, Newer, Say
        from ...state.tasks import Remark, StoredRemarks, Task

        class AddTask(Endpoint):
            \"\"\"Adds a task.\"\"\"
            route, by, source = "POST /tasks", writer, "app/notes.py::add"
            done = From(Add)
            def result(done):
                return Answer(201, id=Task.id) if done == "added" else Answer(409)

        class ListTasks(Endpoint):
            \"\"\"Lists the tasks.\"\"\"
            route, by, source = "GET /tasks", writer, "app/notes.py::answer"
            read = From(Newer)
            def result(read):
                return Answer(200, tasks=read.tasks)

        class EndTask(Endpoint):
            \"\"\"Ends a task.\"\"\"
            route, by, source = "POST /tasks/{task}/end", writer, "app/notes.py::add"
            takes = {"task": Task.id}
            done = From(End)
            def result(done):
                return Answer(200) if done == "ended" else Answer(404)

        class AddRemark(Endpoint):
            \"\"\"Says something of a task.\"\"\"
            route, by, source = "POST /tasks/{task}/remarks", writer, "app/notes.py::add"
            takes = {"task": Task.id}
            done = From(Say)
            def result(done):
                return Answer(201, id=Remark.id) if done == "said" else Answer(409)

        class Look(Action):
            \"\"\"Finds one remark.\"\"\"
            remark = From(StoredRemarks, code="app/notes.py::newest")
            source = "app/notes.py::newest"
            def result(remark):
                return Gives("it") if remark == "kept" else Gives("none")

        class ReadRemark(Endpoint):
            \"\"\"Shows one remark.\"\"\"
            route, by, source = "GET /remarks/{remark}", writer, "app/notes.py::answer"
            takes = {"remark": Remark.id}
            found = From(Look)
            def result(found):
                return Answer(200) if found == "it" else Answer(404)
        """,
}
CODE = '''
class Shelf:
    def listed(self):
        return newest(2)


def newest(most):
    return []


def door():
    return True


def answer():
    return door() and Shelf().listed()


def fetch():
    return answer() or remember()


def remember():
    return None


def lock():
    return None


def paper():
    return None


def add():
    return door() and paper()


def lonely():
    return None
'''


def git(code: Path, *words: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=desk", "-c", "user.email=desk@example.com", *words], cwd=code, check=True, timeout=60)


@contextmanager
def opened(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """The book in an artifacts folder, with the shell in a repository of its code."""
    artifacts, code = tmp_path / "artifacts", tmp_path / "desk"
    lay(artifacts, CASES)
    (code / "app").mkdir(parents=True)
    (code / "app" / "notes.py").write_text(CODE, encoding="utf-8")
    git(code, "init", "-q")
    git(code, "add", ".")
    git(code, "commit", "-qm", "chore: start")
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(artifacts))
    monkeypatch.chdir(code)
    with alone():
        yield artifacts


def told(capsys: pytest.CaptureFixture[str]) -> str:
    return capsys.readouterr().out


def rows(text: str, name: str) -> list[list[str]]:
    """The table under one element, each row as its cells."""
    block = next(part for part in text.split("\n\n") if part.startswith(f"{name}  "))
    return [[cell.strip() for cell in line.split("  ") if cell.strip()] for line in block.splitlines()[1:]]


def changed_in(root: Path, file: str, old: str, new: str) -> None:
    assert old in CASES[file]
    lay(root, {file: CASES[file].replace(old, new)})
