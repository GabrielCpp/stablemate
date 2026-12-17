"""A book's surface, business and state: what passes between them, and what a check refuses."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from servicebook_desk import MODULE, lay
from servicebook_notes import NEXT_DOOR, changed_in, opened, rows, told

from ostler.book.cli import main


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    with opened(tmp_path, monkeypatch) as artifacts:
        yield artifacts


def test_what_shared_code_did_shows_in_every_surface_whose_action_looked_at_it(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", MODULE]) == 0

    assert rows(told(capsys), "WriteNote") == [
        ["paper", "door", "key", "note", "what comes out"],
        ["at hand", "open", "at hand", "absent", "201; writes StoredNotes, kept"],
        ["at hand", "open", "at hand", "kept", "201"],
        ["at hand", "open", "put away", "absent", "201; writes Key, at hand; writes StoredNotes, kept"],
        ["at hand", "open", "put away", "kept", "201; writes Key, at hand"],
        ["at hand", "shut", "any", "any", "403, shut"],
        ["used up", "any", "any", "any", "507, no paper"],
    ]


def test_what_a_surface_did_inside_stays_out_of_the_one_that_asks_it(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lay(root, NEXT_DOOR)

    assert main(["cases", "services.desk.shelf"]) == 0
    assert "writes" not in capsys.readouterr().out


@pytest.mark.parametrize(("changed", "reached"), [
    ("StoredNotes", {"ListNotes", "WriteNote", "Copy"}),
    ("Drawer", {"ListNotes", "WriteNote", "Copy"}),
    ("Note", {"ListNotes", "WriteNote", "Copy"}),
])
def test_a_change_under_a_state_reaches_every_surface_above_it(
    root: Path, capsys: pytest.CaptureFixture[str], changed: str, reached: set[str]) -> None:
    assert main(["cases", "--changed", changed, "--app", "."]) == 0

    text = told(capsys)
    assert {part.split("  ")[0] for part in text.strip().split("\n\n")} == reached


def test_explain_lists_every_surface_that_meets_a_state(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["explain", MODULE, "StoredNotes"]) == 0

    text = capsys.readouterr().out
    assert [line.split()[2] for line in text.splitlines() if line.startswith("  read by")] == ["ListNotes", "WriteNote", "Copy"]
    assert [line.split()[2] for line in text.splitlines() if line.startswith("  written by")] == ["WriteNote"]


@pytest.mark.parametrize(("file", "old", "new", "why"), [
    ("surface/api/notes.py", "added = From(AddNote)", "from ...state.notes import StoredNotes; added = From(StoredNotes)", "a surface takes an action"),
    ("surface/api/notes.py", 'takes = {"door": OpenDoor.door}', 'takes = {"paper": AddNote.paper}', "nothing below it declares"),
    ("state/notes.py", "where = Drawer", "where = None", "does not say where it is"),
    ("state/notes.py", 'permitted = ("absent", "kept")', "permitted = ()", "permits nothing"),
    ("business/notes.py", 'return Gives("no notes")', 'from ostler.book import Answer; return Answer(502, "no notes")', "an action gives a name"),
    ("business/notes.py", 'Writes(StoredNotes, "kept")', 'Writes(StoredNotes, "lost")', "does not permit"),
    ("business/notes.py", 'note == "kept"', 'note == "stored"', "stored"),
    ("surface/api/notes.py", 'read == "no notes"', 'read == "nothing"', "nothing"),
])
def test_check_refuses_a_layer_that_does_not_hold(
    root: Path, capsys: pytest.CaptureFixture[str], file: str, old: str, new: str, why: str) -> None:
    changed_in(root, file, old, new)

    assert main(["check", MODULE, "--app", "."]) == 1
    assert why in capsys.readouterr().out
