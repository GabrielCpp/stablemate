"""Which journeys of a book a change of its text reaches."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from textwrap import dedent

import pytest

from servicebook_notes import opened

from ostler.servicebook.fingerprints import fingerprints

NOTES, JOURNEYS = "services.desk.notes", ("ReadThemBack", "LookAway")


STEPS = """
    from ostler.book import Journey
    from ..surface.api.notes import Copy, ListNotes

    class ReadThemBack(Journey):
        \"\"\"A writer reads back what they wrote.\"\"\"

        def steps(self):
            yield ListNotes.by()

    class LookAway(Journey):
        \"\"\"A writer keeps a copy, by an endpoint that asks for the first one's.\"\"\"

        def steps(self):
            yield Copy.by()
"""


@pytest.fixture
def both(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    with opened(tmp_path, monkeypatch) as artifacts:
        journeys = artifacts / "services" / "desk" / "notes" / "proving" / "journeys.py"
        journeys.parent.mkdir(parents=True)
        journeys.write_text(dedent(STEPS).lstrip("\n"), encoding="utf-8")
        yield artifacts


@pytest.mark.parametrize(("file", "old", "new", "moved"), [
    ("proving/journeys.py", "yield ListNotes.by()", "yield ListNotes.by()\n        yield ListNotes.by()", {"ReadThemBack"}),
    ("surface/api/notes.py", "class Copy(Endpoint):", "class Copy(Endpoint):\n    kept = True", {"LookAway"}),
    ("surface/api/notes.py", "class ListNotes(Endpoint):", "class ListNotes(Endpoint):\n    kept = True", {"ReadThemBack", "LookAway"}),
    ("proving/journeys.py", "yield ListNotes.by()", "yield ListNotes.by()  # once", set[str]()),
    ("proving/journeys.py", "class ReadThemBack", "assert True\n\nclass ReadThemBack", {"ReadThemBack", "LookAway"}),
    ("service.py", 'about="', 'about="Now ', {"ReadThemBack", "LookAway"}),
], ids=["its own steps", "an endpoint one asks for", "an endpoint both ask for", "a comment", "a statement that defines nothing", "the service"])
def test_a_change_of_the_book_moves_the_fingerprint_of_each_journey_that_stands_on_it(
    both: Path, file: str, old: str, new: str, moved: set[str],
) -> None:
    before = fingerprints(both, NOTES, JOURNEYS)
    edited = both / "services" / "desk" / "notes" / file
    text = edited.read_text(encoding="utf-8")
    assert old in text
    edited.write_text(text.replace(old, new), encoding="utf-8")

    after = fingerprints(both, NOTES, JOURNEYS)

    assert set(before) == {"ReadThemBack", "LookAway"}
    assert {name for name in before if after[name] != before[name]} == moved


def test_a_change_of_the_stack_moves_every_fingerprint(both: Path) -> None:
    before = fingerprints(both, NOTES, JOURNEYS)
    stack = both / "services" / "desk" / "stack" / "stack.yml"
    stack.parent.mkdir(exist_ok=True)
    stack.write_text("services: [notes, database]\n", encoding="utf-8")

    after = fingerprints(both, NOTES, JOURNEYS)

    assert all(after[name] != before[name] for name in JOURNEYS)


def test_a_book_whose_imports_hide_what_it_uses_gives_no_fingerprint(both: Path) -> None:
    journeys = both / "services" / "desk" / "notes" / "proving" / "journeys.py"
    journeys.write_text("from services.desk.notes.surface.api.notes import *\n" + journeys.read_text(encoding="utf-8"), encoding="utf-8")

    assert fingerprints(both, NOTES, JOURNEYS) == {}
