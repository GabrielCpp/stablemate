"""A body of the wrong shape is a value of a condition: the book says what the request carries, and a play sends it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from servicebook_desk import LAYERED, MODULE, STACK, DeskStack, Notes, alone, desk_stack, lay, served

from ostler.servicebook.cases import Reader
from ostler.servicebook.commands import play_on
from ostler.servicebook.invariants import _check_carried
from ostler.servicebook.loading import Library
from ostler.servicebook.report import Report
from ostler.servicebook.stack import read_stack

SERVICE = LAYERED["service.py"].replace("about=", "format=1, about=", 1)
BUSINESS = LAYERED["business/notes.py"].replace("import Action,", "import Action, Carries, Condition,").replace(
    """source = "app/notes.py::add"
            def result(text):
""",
    """shape = Condition({"text": Note, "no text": Carries(text=[42])}, code="app/notes.py::add")
            source = "app/notes.py::add"
            def result(text, shape):
                if shape == "no text":
                    return Gives("no text at all")
""",
)
SURFACE = LAYERED["surface/api/notes.py"].replace(
    "def result(kept):\n",
    """def result(kept):
                if kept == "no text at all":
                    return Answer(422, "text is no text")
""",
)
JOURNEYS = """
    from ostler.book import Journey
    from ..model import writer
    from ..surface.api.notes import AddNote

    class SendAList(Journey):
        \"\"\"A program sends a list where the text goes.\"\"\"
        def steps(self):
            refused = yield AddNote.by(writer, text=[42])
            assert refused.code == 422
    """


class Typed(Notes):
    """The service, which refuses a text that is no text unless it is told to be lax."""

    lax = False

    def add(self, sent: dict[str, Any]) -> tuple[int, Any]:
        if isinstance(sent.get("text"), list) and not self.lax:
            return 422, "text is no text"
        return super().add(sent)


def play(root: Path, only: str, notes: Notes, **files: str) -> Report:
    lay(root, {**LAYERED, "business/notes.py": BUSINESS, "surface/api/notes.py": SURFACE, "proving/journeys.py": JOURNEYS, **files})
    with alone(), served(notes) as address:
        library = Library(root)
        file = root / "services" / "desk" / "stack" / "stack.yml"
        file.write_text(STACK, encoding="utf-8")
        read = read_stack(file, {}, root / "home")
        stack = DeskStack(read.file, {}, read.home, parts=read.parts)
        stack.address = address
        return play_on(stack, library, library.book(MODULE), (only,))


def test_a_step_that_sends_what_a_value_carries_meets_the_case_of_that_value(tmp_path: Path) -> None:
    report = play(tmp_path, "SendAList", Typed())

    assert report.findings == [], report.text()
    assert report.counts == {"journeys": [1, 1]}


def test_a_service_that_takes_the_wrong_shape_is_a_finding(tmp_path: Path) -> None:
    lax = Typed(most=100)
    lax.lax = True

    assert [each.element for each in play(tmp_path, "SendAList", lax).findings] == ["AddNote"]


def test_a_play_of_the_endpoint_sends_the_wrong_shape_with_no_journey(tmp_path: Path) -> None:
    lax = Typed(most=100)
    lax.lax = True

    held = play(tmp_path / "held", "AddNote", Typed(), **{"service.py": SERVICE})
    found = play(tmp_path / "lax", "AddNote", lax, **{"service.py": SERVICE})

    assert held.findings == [], held.text()
    assert "422" in found.text(), found.text()


FORWARDS = {
    **LAYERED,
    "service.py": SERVICE,
    "business/notes.py": LAYERED["business/notes.py"].replace("import Action,", "import Action, Carries, Condition,") + """
        class PinNotes(Action):
            \"\"\"Pins the notes a list names.\"\"\"
            named = Condition({"kept": Carries(pins=[{"note": Note.id}]), "unknown": Carries(pins=[{"note": "n-none"}])}, code="app/notes.py::add")
            source = "app/notes.py::add"
            def result(named):
                return Gives("pinned") if named == "kept" else Gives("not there")
        """,
    "surface/api/notes.py": LAYERED["surface/api/notes.py"].replace("KeepNote, ReadNotes", "KeepNote, PinNotes, ReadNotes").replace(
        "import Answer,", "import Answer, Field,") + """
        class Pin(Endpoint):
            \"\"\"Pins several notes at once.\"\"\"
            route = "POST /pins"
            by = writer
            takes = {"pins": Field(list)}
            pinned = From(PinNotes)
            source = "app/notes.py::add"
            def result(pinned):
                return Answer(204) if pinned == "pinned" else Answer(404)
        """,
    "proving/fixtures.py": """
        from ostler.book import fixture
        from ..model import Note, writer
        from ..surface.api.notes import AddNote

        @fixture(Note)
        def kept_note():
            \"\"\"A note somebody kept.\"\"\"
            return (yield AddNote.by(writer, text="buy milk"))
        """,
    "proving/journeys.py": """
        from ostler.book import Journey
        from ..model import writer
        from ..surface.api.notes import Pin
        from .fixtures import kept_note

        class PinOne(Journey):
            \"\"\"A writer pins a note, and one that never was.\"\"\"
            def steps(self):
                note = yield kept_note()
                done = yield Pin.by(writer, pins=[{"note": note.id}])
                assert done.code == 204
                refused = yield Pin.by(writer, pins=[{"note": "n-none"}])
                assert refused.code == 404
        """,
}


class Pins(Notes):
    """The service, which pins the notes it keeps and knows no other."""

    def __init__(self) -> None:
        super().__init__()
        self.pinned = list[str]()

    def add(self, sent: dict[str, Any]) -> tuple[int, Any]:
        if "pins" not in sent:
            return super().add(sent)
        named = [each["note"] for each in sent["pins"]]
        if not {*named} <= {each["id"] for each in self.kept}:
            return 404, ""
        self.pinned += named
        return 204, ""


def pinning(root: Path, only: str, notes: Notes, files: dict[str, str]) -> Report:
    lay(root, files)
    with alone(), served(notes) as address:
        library = Library(root)
        return play_on(desk_stack(root, address), library, library.book(MODULE), (only,))


def test_a_case_sends_the_id_its_fixture_made_inside_the_body(tmp_path: Path) -> None:
    notes = Pins()

    report = pinning(tmp_path, "Pin", notes, FORWARDS)

    assert report.findings == [], report.text()
    assert report.counts["boxes"] == [2, 2], report.text()
    assert notes.pinned == [notes.kept[0]["id"]]


def test_a_journey_that_sends_a_made_id_meets_the_value_that_carries_one(tmp_path: Path) -> None:
    report = pinning(tmp_path, "PinOne", Pins(), FORWARDS)

    assert report.findings == [], report.text()
    assert report.counts == {"journeys": [1, 1]}


@pytest.mark.parametrize(("files", "why"), [
    ({"proving/fixtures.py": "", "proving/journeys.py": ""},
     "Pin: named['kept'] carries Note.id, and no fixture makes a Note"),
    ({"business/notes.py": FORWARDS["business/notes.py"].replace('{"note": Note.id}', '{"note": Note.text}')},
     "Pin: named['kept'] carries Note.text, which is no id: a request carries plain values and the ids of records"),
])
def test_an_id_no_fixture_makes_and_a_field_that_is_no_id_are_refused(tmp_path: Path, files: dict[str, str], why: str) -> None:
    lay(tmp_path, {**FORWARDS, **files})
    with alone():
        library = Library(tmp_path)
        said = list(_check_carried(library.book(MODULE), Reader(library)))

    assert said == [why]


def test_a_value_that_carries_a_field_the_endpoint_does_not_take_is_refused(tmp_path: Path) -> None:
    lay(tmp_path, {**LAYERED, "business/notes.py": BUSINESS.replace("Carries(text=", "Carries(words="), "surface/api/notes.py": SURFACE})
    with alone():
        library = Library(tmp_path)
        said = list(_check_carried(library.book(MODULE), Reader(library)))

    assert said == ["AddNote takes no words, which shape['no text'] says a request carries"]
