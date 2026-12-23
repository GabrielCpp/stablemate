"""A folder a program writes in is an entry of its book: a play puts, reads, lists and removes the files there."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest
from PIL import Image

from servicebook_desk import LAYERED, MODULE, STACK, DeskStack, Notes, alone, lay, served

from ostler.servicebook.checking import _addresses
from ostler.servicebook.commands import play_on
from ostler.servicebook.folders import file_ask, folders_told
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.report import Report
from ostler.servicebook.stack import read_stack

SERVICE = LAYERED["service.py"].replace('address="notes"),', 'address="notes"), Entry("copies", "files", address="copies"),')
FOLDERS = STACK + """
folders:
  copies: {of: notes, at: "{dir}/out"}
"""
COPIES = """
    from ostler.book import Answer, Endpoint, Field, From, OneOf, Record
    from ...business.copies import SeeCopies
    from ...model import writer

    class Copy(Record):
        \"\"\"A copy of a note in a file.\"\"\"
        read_by = "ReadCopy"
        shelf = Field(str, least=1)
        title = Field(str, least=1)
        text = Field(str, least=1)

    class PutCopy(Endpoint):
        \"\"\"Puts a copy of a note in the folder.\"\"\"
        route = "PUT /{shelf}/note.md"
        by = writer
        takes = {"shelf": Copy.shelf, "title": Copy.title, "text": Copy.text}
        place = OneOf("new", "old", alone="the writer picks it", code="app/notes.py::add")
        source = "app/notes.py::add"
        def result(place):
            return Answer(201) if place == "new" else Answer(204)

    class ReadCopy(Endpoint):
        \"\"\"Reads the copy of a note.\"\"\"
        route = "GET /{shelf}/note.md"
        by = writer
        takes = {"shelf": Copy.shelf}
        place = OneOf("held", "bare", alone="the writer picks it", code="app/notes.py::add")
        source = "app/notes.py::listed"
        def result(place):
            return Answer(200, title=Copy.title, text=Copy.text) if place == "held" else Answer(404)

    class ListCopies(Endpoint):
        \"\"\"Lists the copies.\"\"\"
        route = "GET /"
        by = writer
        seen = From(SeeCopies)
        source = "app/notes.py::listed"
        def result(seen):
            return Answer(200, entries=seen.entries)
    """
FILES = """
    from ostler.book import Action, Field, Gives, InMemory, Newest, Record, State

    class CopyFile(Record):
        \"\"\"A file of the folder.\"\"\"
        path = Field(str, least=1)
        unique = ("path",)
        read_by = "ListCopies"

    class StoredCopies(State):
        \"\"\"Every file.\"\"\"
        where = InMemory("the folder")
        each = CopyFile
        permitted = ("absent", "kept")

    class SeeCopies(Action):
        \"\"\"Sees every file.\"\"\"
        stored = Newest(StoredCopies, most=100, code="app/notes.py::listed")
        source = "app/notes.py::listed"
        def result(stored):
            return Gives("the files", entries=stored)
    """
JOURNEYS = """
    from ostler.book import Journey
    from ..model import writer
    from ..surface.copies.files import ListCopies, PutCopy, ReadCopy

    class CopyANote(Journey):
        \"\"\"A writer copies a note to the folder and reads it there.\"\"\"
        def steps(self):
            yield PutCopy.by(writer, shelf="home", title="Milk", text="buy milk\\n")
            held = yield ReadCopy.by(writer, shelf="home")
            assert held.title == "Milk"
            listed = yield ListCopies.by(writer)
            assert [each.path for each in listed.entries] == ["home/note.md"]
    """


def folder_stack(root: Path, address: str) -> DeskStack:
    file = root / "services" / "desk" / "stack" / "stack.yml"
    file.write_text(FOLDERS, encoding="utf-8")
    read = read_stack(file, {}, root / "copies")
    stack = DeskStack(read.file, {}, read.home, parts=read.parts, folders=read.folders)
    stack.address = address
    return stack


def play(root: Path, journeys: str = JOURNEYS) -> Report:
    lay(root, {**LAYERED, "service.py": SERVICE, "business/copies.py": FILES, "surface/copies/files.py": COPIES, "proving/journeys.py": journeys})
    with alone(), served(Notes()) as address:
        library = Library(root)
        return play_on(folder_stack(root, address), library, library.book(MODULE), ("CopyANote",))


def test_a_journey_writes_a_file_and_reads_back_what_it_holds(tmp_path: Path) -> None:
    report = play(tmp_path)

    assert [each.service for each in report.findings] == [], report.text()
    assert report.counts == {"journeys": [1, 1]}
    assert next(tmp_path.glob("copies/**/out/home/note.md")).read_text(encoding="utf-8") == "---\ntitle: Milk\n---\nbuy milk\n"


@pytest.mark.parametrize("path", ["home", "/home"])
def test_the_address_of_a_folder_and_a_path_in_it_is_a_path_on_disk(tmp_path: Path, path: str) -> None:
    named = JOURNEYS.replace("import Journey", "import Journey, address").replace('text="buy milk\\n"', f'text=address("copies", "{path}")')
    report = play(tmp_path, named)

    assert [each.service for each in report.findings] == [], report.text()
    note = next(tmp_path.glob("copies/**/out/home/note.md"))
    assert note.read_text(encoding="utf-8").split("---\n")[2] == str(note.parent)


def test_a_file_that_does_not_hold_what_the_journey_expects_is_a_finding(tmp_path: Path) -> None:
    found = play(tmp_path, JOURNEYS.replace('held.title == "Milk"', 'held.title == "Tea"')).findings

    assert [each.element.split()[0] for each in found] == ["CopyANote"]


def test_an_entry_at_a_folder_of_the_stack_checks_and_one_at_no_folder_does_not(tmp_path: Path) -> None:
    lay(tmp_path, {**LAYERED, "service.py": SERVICE})
    with alone():
        library = Library(tmp_path)
        book, stack = library.book(MODULE), folder_stack(tmp_path, "")

        assert list(_addresses(library, book, lambda *_: stack)) == []
        stack.folders.clear()
        assert list(_addresses(library, book, lambda *_: stack)) == ["the entry copies is at copies, and the stack has notes"]


def test_a_folder_in_the_home_of_an_app_follows_the_open_session(tmp_path: Path) -> None:
    folders = folders_told({"folders": {"copies": {"of": "app", "at": "{home}/copies"}}})

    with pytest.raises(BookError, match="no step has opened yet"):
        folders.placed("copies", tmp_path)
    folders.home = lambda: tmp_path / "session"
    assert folders.placed("copies", tmp_path) == f"{tmp_path}/session/copies"


@pytest.mark.parametrize(("method", "path", "body", "status"), [
    ("GET", "/gone.md", None, 404),
    ("GET", "/kept/", None, 200),
    ("GET", "/kept", None, 404),
    ("GET", "/kept/a.md/", None, 404),
    ("GET", "/../secret.md", None, 403),
    ("GET", "/kept/a%20b.json", None, 200),
    ("GET", "/kept/broken.json", None, 415),
    ("GET", "/kept/broken.png", None, 415),
    ("PUT", "/new/one.md", {"text": "x"}, 201),
    ("PUT", "/kept/a.md", {"text": "x"}, 204),
    ("PUT", "/kept/", {"text": "x"}, 405),
    ("DELETE", "/kept/a.md", None, 204),
    ("DELETE", "/kept/", None, 405),
    ("POST", "/kept/a.md", {}, 405),
])
def test_a_folder_answers_as_a_service_does(tmp_path: Path, method: str, path: str, body: object, status: int) -> None:
    folder = tmp_path / "out"
    (folder / "kept").mkdir(parents=True)
    for name, text in (("a.md", "hello"), ("a b.json", '{"n": 1}'), ("broken.json", "{")):
        (folder / "kept" / name).write_text(text, encoding="utf-8")
    (folder / "kept" / "broken.png").write_bytes(b"\x89PNG and no picture")
    (tmp_path / "secret.md").write_text("no", encoding="utf-8")

    assert file_ask(folder, method, path, json.dumps(body).encode() if body is not None else None)[0] == status


def test_a_folder_the_app_has_not_made_yet_holds_no_file(tmp_path: Path) -> None:
    assert file_ask(tmp_path / "out", "GET", "/", None)[0] == 404


def test_a_listing_leaves_out_nothing_the_folder_holds(tmp_path: Path) -> None:
    folder = tmp_path / "out"
    (folder / "epics" / "bare").mkdir(parents=True)
    (folder / "epics" / "one.md").write_text("hello", encoding="utf-8")
    (folder / "gone").symlink_to(tmp_path / "nowhere")
    (folder / "linked").symlink_to(folder / "epics", target_is_directory=True)
    os.mkfifo(folder / "inbox")

    assert file_ask(folder, "GET", "/", None) == (
        200, {"entries": [{"path": each} for each in ("epics/bare/", "epics/one.md", "gone", "inbox", "linked")]})


def test_a_file_that_is_no_text_answers_what_tells_it_from_another(tmp_path: Path) -> None:
    held = b"PK\x03\x04\xff\xfe"
    (tmp_path / "all.zip").write_bytes(held)

    assert file_ask(tmp_path, "GET", "/all.zip", None) == (200, {"digest": hashlib.sha256(held).hexdigest(), "size": len(held)})


def test_a_picture_answers_its_measures_and_its_colours_most_used_first(tmp_path: Path) -> None:
    picture = Image.new("RGB", (4, 3), (60, 160, 60))
    picture.putpixel((1, 1), (230, 30, 30))
    picture.save(tmp_path / "map.png")

    status, told = file_ask(tmp_path, "GET", "/map.png", None)

    assert (status, told["width"], told["height"]) == (200, 4, 3)
    assert told["colours"] == [{"colour": "#3ca03c", "pixels": 11}, {"colour": "#e61e1e", "pixels": 1}]


def test_a_photo_answers_its_twenty_most_used_colours(tmp_path: Path) -> None:
    picture = Image.new("RGB", (30, 1))
    picture.putdata([(each, 0, 0) for each in range(30)])
    picture.save(tmp_path / "photo.png")

    assert len(file_ask(tmp_path, "GET", "/photo.png", None)[1]["colours"]) == 20


def test_a_picture_nothing_here_can_open_says_what_to_install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "map.png").write_bytes(b"\x89PNG")
    monkeypatch.setitem(sys.modules, "PIL", None)

    with pytest.raises(BookError, match="needs Pillow"):
        file_ask(tmp_path, "GET", "/map.png", None)


def test_an_address_of_an_entry_the_book_lacks_names_the_entry_and_the_book(tmp_path: Path) -> None:
    named = JOURNEYS.replace("import Journey", "import Journey, address").replace('text="buy milk\\n"', 'text=address("copier", "home")')

    report = play(tmp_path, named)

    assert f"address('copier') names no entry point of {MODULE}" in report.text()
