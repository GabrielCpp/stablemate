"""A body of the wrong shape is a value of a condition: the book says what the request carries, and a play sends it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from servicebook_desk import LAYERED, MODULE, STACK, DeskStack, Notes, alone, lay, served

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


def test_a_value_that_carries_a_field_the_endpoint_does_not_take_is_refused(tmp_path: Path) -> None:
    lay(tmp_path, {**LAYERED, "business/notes.py": BUSINESS.replace("Carries(text=", "Carries(words="), "surface/api/notes.py": SURFACE})
    with alone():
        library = Library(tmp_path)
        said = list(_check_carried(library.book(MODULE), Reader(library)))

    assert said == ["AddNote takes no words, which shape['no text'] says a request carries"]
