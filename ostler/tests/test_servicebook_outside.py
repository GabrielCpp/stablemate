"""A play of what a book reaches outside its own service: a program's command line and the systems it asks."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent
from typing import Any

from servicebook_desk import LAYERED, MODULE, Notes, alone, desk_stack, lay, served

from ostler.servicebook.commands import play_on
from ostler.servicebook.loading import Library
from ostler.servicebook.report import Report
from ostler.servicebook.stack import Ran

REACHING = LAYERED | {
    "service.py": """
        from ostler.book import Entry, Service

        service = Service("notes", about="Keeps short notes.", app="app",
                          entries=(Entry("api", "http", address="notes"), Entry("cli", "command", address="desk")))
        """,
    "surface/cli/count.py": """
        from ostler.book import Answer, Command, Dependency, From, OneOf, Setting
        from services.third_party.clock.api.hour import ReadHour
        from ..api.notes import ListNotes

        clock = Dependency("services.third_party.clock", stood_in_by="clock")

        class CountNotes(Command):
            \"\"\"Says the hour, and that the notes can be read.\"\"\"
            typed = "desk count"
            address = Setting("NOTES_URL", OneOf("an address", of=ListNotes), code="app/notes.py::listed")
            hour = From(ReadHour, "does not answer", code="app/notes.py::listed")
            source = "app/notes.py::listed"
            def result(address, hour):
                if address != "an address":
                    return Answer(2, "no address")
                return Answer(1, "no hour") if hour == "does not answer" else Answer(0, "the notes are there")
        """,
    "proving/count.py": """
        from ostler.book import Journey
        from ..model import writer
        from ..surface.cli.count import CountNotes

        class CountThem(Journey):
            \"\"\"A writer asks whether the notes are there.\"\"\"
            def steps(self):
                yield CountNotes.by(writer)
        """,
}
CLOCK = {
    "service.py": """
        from ostler.book import Entry, Service

        service = Service("clock", about="Tells the hour.", documentation=("https://clock.example.com",),
                          entries=(Entry("api", "http", address="clock"),))
        """,
    "api/hour.py": """
        from ostler.book import Answer, Endpoint

        class ReadHour(Endpoint):
            \"\"\"Tells the hour.\"\"\"
            route = "GET /hour"
            answers = (Answer(200),)
            source = "https://clock.example.com/hour"
        """,
}
STACK = """
services:
  notes:
    about: the service itself
    address: notes
  desk:
    about: its program
    address: desk
  clock:
    about: what stands in for the clock
    address: clock
"""


def play(root: Path, ran: dict[tuple[str, ...], Ran], *asked: str) -> Report:
    lay(root, REACHING)
    for name, text in CLOCK.items():
        file = root / "services" / "third_party" / "clock" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(dedent(text).lstrip("\n"), encoding="utf-8")
    (root / "services" / "desk" / "stack" / "stack.yml").write_text(STACK, encoding="utf-8")
    with alone(), served(Notes()) as address:
        library, stack = Library(root), desk_stack(root, address)
        stack.ran = ran
        stack.asked = tuple[dict[str, Any], ...](
            {"caller": "desk", "service": "clock", "method": "GET", "path": path} for path in asked)
        return play_on(stack, library, library.book(MODULE), ())


COUNTED: dict[tuple[str, ...], Ran] = {("count",): Ran(0, "the notes are there", "")}


def test_a_command_runs_with_its_own_words_and_the_address_of_the_endpoint_its_setting_names(tmp_path: Path) -> None:
    report = play(tmp_path, COUNTED, "/hour")

    assert report.findings == [], report.text()
    assert report.counts["journeys"] == [4, 4]


def test_a_command_that_says_something_else_is_a_finding(tmp_path: Path) -> None:
    report = play(tmp_path, {("count",): Ran(0, "the notes are gone", "")}, "/hour")

    assert ["CountNotes"] == [each.element.split(",")[0] for each in report.findings], report.text()


def test_a_call_to_another_system_that_no_element_names_is_a_finding(tmp_path: Path) -> None:
    report = play(tmp_path, COUNTED, "/hour", "/minute")

    assert ["asked it GET /minute"] == [each.service for each in report.findings], report.text()
