"""A journey stops the server behind an entry point, and the next journey finds the whole app again."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from servicebook_desk import BOOK, MODULE, Notes, alone, desk_stack, lay, served

from ostler.servicebook.commands import play_on
from ostler.servicebook.loading import Library

OUTAGE = """
    from ostler.book import Journey
    from ostler.servicebook import start, stop
    from ..model import writer
    from ..notes import AddNote

    class Outage(Journey):
        \"\"\"The server goes away and comes back.\"\"\"
        def steps(self):
            {steps}
            note = yield AddNote.by(writer, text="buy milk")
            assert note.text == "buy milk"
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
