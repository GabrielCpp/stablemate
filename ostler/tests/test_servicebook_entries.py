"""What a journey does to the app and the person: a server that stops, an empty app, a wrong line, a new proof."""

from __future__ import annotations

from collections.abc import Iterator
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from servicebook_desk import BOOK, MODULE, Notes, alone, desk_stack, lay, served

from ostler.servicebook import entries, proving, supplied
from ostler.servicebook.commands import play_on
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.play import Player
from ostler.servicebook.report import Report
from ostler.servicebook.stack import Ran

OUTAGE = """
    from ostler.book import Journey
    from ostler.servicebook import Entry, start, stop
    from ..model import writer
    from ..notes import AddNote

    OTHER = Entry("other", "http", address="notes")

    class Outage(Journey):
        \"\"\"The server goes away and comes back.\"\"\"
        def steps(self):
            {steps}
            note = yield AddNote.by(writer, text="buy milk")
            assert note.text == "buy milk"
    """


SIGN_IN = """
    from ostler.book import Actor, Answer, Endpoint, Field, Opaque, secret

    class SignIn(Endpoint):
        \"\"\"Gives a person a proof of who they are.\"\"\"
        route = "POST /sign-in"
        takes = {"email": Field(str), "password": Field(str)}
        answers = (Answer(200, {"proof": Opaque()}),)
        source = "app/notes.py::add"

    reader = Actor("reader", signs_in=SignIn, told={"email": "reader@example.com", "password": secret()})
    """


@pytest.fixture
def root(tmp_path: Path) -> Iterator[Path]:
    with alone():
        yield tmp_path


def gate_after(root: Path, monkeypatch: pytest.MonkeyPatch, *steps: str) -> tuple[list[str], str]:
    """What the play asked of the gate, in order, for a journey of these steps, and what it reports."""
    asked = list[str]()
    lay(root, {**BOOK, "proving/outage.py": OUTAGE.format(steps=("\n" + " " * 12).join(steps))})
    library = Library(root)
    with served(Notes()) as address:
        stack = desk_stack(root, address)
        monkeypatch.setattr(stack, "_gate", lambda *words, **_: asked.append("/".join(words)))
        report = play_on(stack, library, library.book(MODULE), ("Outage",))
    return asked, report.text()


@pytest.mark.parametrize("steps", [
    ('yield stop("api")', 'yield stop("api")', 'yield start("api")'),
    ('yield stop("api")',),
    ("yield stop(OTHER)",),
])
def test_a_stopped_entry_is_cut_until_a_step_or_the_end_of_the_journey_starts_it(
    root: Path, monkeypatch: pytest.MonkeyPatch, steps: tuple[str, ...]
) -> None:
    assert gate_after(root, monkeypatch, *steps)[0] == ["cut/notes", "restore/notes"]


@pytest.mark.parametrize(("step", "fault"), [
    ('yield start("api")', "no step stopped"),
    ('yield stop("door")', "no entry point named door"),
])
def test_a_step_that_names_nothing_to_stop_or_start_is_told(
    root: Path, monkeypatch: pytest.MonkeyPatch, step: str, fault: str
) -> None:
    asked, told = gate_after(root, monkeypatch, step)

    assert asked == []
    assert fault in told


BEFORE = """
    from ostler.book import Journey
    from ..model import writer
    from ..notes import AddNote, ListNotes

    class AddOne(Journey):
        \"\"\"A writer adds a note.\"\"\"
        def steps(self):
            yield AddNote.by(writer, text="buy milk")

    class BeforeAnyNote(Journey):
        \"\"\"A writer opens the app that nobody used.\"\"\"
        starts_empty = True

        def steps(self):
            read = yield ListNotes.by(writer)
            assert [*read.notes] == []
    """


@pytest.mark.parametrize(("only", "started_again"), [
    (("AddOne", "BeforeAnyNote"), 1),
    (("BeforeAnyNote",), 0),
])
def test_a_journey_that_starts_empty_finds_none_of_the_data_of_the_ones_before(
    root: Path, monkeypatch: pytest.MonkeyPatch, only: tuple[str, ...], started_again: int
) -> None:
    notes, started = Notes(), list[Path]()

    def renew(books: Path, _: object) -> None:
        started.append(books)
        notes.kept.clear()

    monkeypatch.setattr(entries, "renew", renew)
    lay(root, {**BOOK, "proving/before.py": BEFORE})
    library = Library(root)
    with served(notes) as address:
        stack = desk_stack(root, address)
        stack.up()
        report = play_on(stack, library, library.book(MODULE), only)

    assert report.findings == []
    assert len(started) == started_again


PROGRAM = """
    from ostler.book import Answer, Command, Field

    class PrintNotes(Command):
        \"\"\"Prints every note.\"\"\"
        typed = "notes print"
        settings = {"NOTES_URL": Field(str)}
        answers = (Answer(0),)
        source = "app/notes.py::listed"
    """


def desk_player(root: Path, address: str = "http://notes.localhost") -> Player:
    stack = desk_stack(root, address)
    stack.ran = {("notes", "prnt", "--all"): Ran(2, "", "unknown command prnt")}
    return Player(Library(root), stack, Report(MODULE, "local", lambda _: None))


def test_a_line_typed_wrong_reaches_the_program_as_it_was_typed(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lay(root, {**BOOK, "program.py": PROGRAM, "service.py": """
        from ostler.book import Entry, Service

        service = Service("notes", about="Keeps short notes.", app="app",
                          entries=(Entry("api", "http", address="notes"), Entry("cli", "command", address="notes")))
        """})
    player = desk_player(root)
    monkeypatch.setattr(player.stack, "settings", lambda _: {"NOTES_URL": "http://notes.localhost"})
    book = player.library.book(MODULE)

    printed: Any = player.entries.act(book, proving.typed("notes prnt --all", None))

    assert (printed.code, printed.text) == (2, "unknown command prnt")
    with pytest.raises(BookError, match="no program that 'jot list' starts"):
        player.entries.act(book, proving.typed("jot list", None))


def test_a_person_who_signs_in_again_is_the_same_person_with_a_new_proof(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lay(root, {**BOOK, "sign_in.py": SIGN_IN})
    player = desk_player(root)
    proofs = iter(("first", "second"))
    asked = list[dict[str, Any]]()

    def ask(_: object, __: object, told: dict[str, Any]) -> SimpleNamespace:
        asked.append(told)
        return SimpleNamespace(proof=next(proofs))

    monkeypatch.setattr(player, "ask", ask)
    book = player.library.book(MODULE)
    reader = import_module(f"{MODULE}.sign_in").reader
    before = player.account(reader)
    player.entries.act(book, proving.signed_in_again(reader))

    assert (before.proof, player.account(reader).proof) == ("first", "second")
    assert asked[0] == asked[1]


def test_a_secret_a_journey_makes_once_is_sent_the_same_each_time() -> None:
    def sent(given: Any) -> str:
        return Player.value(cast(Any, SimpleNamespace(stack=SimpleNamespace(secret={"door": "of the stack"}))), given, MODULE)

    password = supplied.secret()

    assert sent(password) == sent(password)
    assert sent(password) != sent(supplied.secret())
    assert sent(supplied.renewed(password)) != sent(password)
    assert sent(supplied.renewed(supplied.secret("door"))) == "of the stack"
