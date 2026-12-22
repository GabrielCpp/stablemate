"""A stand-in that keeps what it was sent is an entry of the book, so a journey reads the mail an app sent."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from servicebook_desk import LAYERED, MODULE, DeskStack, Notes, alone, desk_stack, lay, served

from ostler.servicebook.commands import play_on
from ostler.servicebook.loading import Library
from ostler.servicebook.report import Report

SERVICE = LAYERED["service.py"].replace('address="notes"),', 'address="notes"), Entry("mailbox", "http", address="clock"),')
LETTERS = """
    from ostler.book import Action, Answer, Endpoint, Field, From, Gives, Listed, Record
    from ...model import writer

    class Letter(Record):
        \"\"\"A letter the app sent.\"\"\"
        id = Field(str, least=1)
        text = Field(str, least=1)

    class SeeLetters(Action):
        \"\"\"Sees every letter the app sent.\"\"\"
        source = "app/notes.py::listed"
        def result(self):
            return Gives("the letters", notes=Listed(Letter, most=20))

    class ReadTheMail(Endpoint):
        \"\"\"Reads the letters the stand-in was sent.\"\"\"
        entry = "mailbox"
        route = "GET /requests"
        by = writer
        seen = From(SeeLetters)
        source = "app/notes.py::listed"
        def result(self):
            return Answer(200, notes=self.seen.notes)
    """
JOURNEYS = """
    from ostler.book import Journey, until
    from ..model import writer
    from ..surface.api.notes import AddNote
    from ..surface.mailbox.letters import ReadTheMail

    class HearOfANote(Journey):
        \"\"\"A writer adds a note and receives a letter about it.\"\"\"
        def steps(self):
            yield AddNote.by(writer, text="buy milk")
            mail = yield until(ReadTheMail.by(writer), lambda answer: answer.notes, within="1 seconds")
            assert [each.text for each in mail.notes] == ["New: buy milk"]
    """


@dataclass
class Mailing(Notes):
    """The service, which sends a letter for each note."""

    mailbox: Notes = field(default_factory=Notes)
    greeting: str = "New"

    def add(self, sent: dict[str, Any]) -> tuple[int, Any]:
        self.mailbox.kept.append({"id": "m-0", "text": f"{self.greeting}: {sent.get('text')}"})
        return super().add(sent)


class MailStack(DeskStack):
    mail = ""

    def addresses(self) -> dict[str, str]:
        return {"notes": self.address, "clock": self.mail}


def play(root: Path, app: Mailing) -> Report:
    lay(root, {**LAYERED, "service.py": SERVICE, "surface/mailbox/letters.py": LETTERS, "proving/journeys.py": JOURNEYS})
    with alone(), served(app) as address, served(app.mailbox) as mail:
        read = desk_stack(root, address)
        stack = MailStack(read.file, {}, read.home, parts=read.parts)
        stack.address, stack.mail = address, mail
        library = Library(root)
        return play_on(stack, library, library.book(MODULE), ("HearOfANote",))


def test_a_journey_reads_the_letter_the_app_sent(tmp_path: Path) -> None:
    report = play(tmp_path, Mailing())

    assert [each.service for each in report.findings] == [], report.text()
    assert report.counts == {"journeys": [1, 1]}


def test_a_letter_that_says_something_else_is_a_finding(tmp_path: Path) -> None:
    found = play(tmp_path, Mailing(greeting="Old")).findings

    assert [each.element.split()[0] for each in found] == ["HearOfANote"]
