"""A play of a book in the new form: a true book gives no finding, and each false claim gives one."""

from __future__ import annotations

from pathlib import Path

import pytest

from servicebook_desk import BOOK, LAYERED, MODULE, Notes, alone, desk_stack, lay, served

from ostler.servicebook.commands import play_on
from ostler.servicebook.loading import Library
from ostler.servicebook.report import Report


def play(root: Path, notes: Notes, files: dict[str, str] | None = None, only: tuple[str, ...] = ()) -> Report:
    lay(root, files or BOOK)
    with alone(), served(notes) as address:
        library = Library(root)
        return play_on(desk_stack(root, address), library, library.book(MODULE), only)


def told(report: Report) -> list[tuple[str, str, str]]:
    return [(each.kind, each.element, f"{each.book} / {each.service}") for each in report.findings]


def with_claim(old: str, new: str, book: dict[str, str] = BOOK) -> dict[str, str]:
    changed = {name: text.replace(old, new) for name, text in book.items()}
    assert changed != book
    return changed


def test_a_true_book_plays_with_no_finding(tmp_path: Path) -> None:
    report = play(tmp_path, Notes())

    assert told(report) == [], report.text()
    assert report.counts["journeys"] == [1, 1]
    assert report.counts["rules"] == [1, 1]


@pytest.mark.parametrize(("notes", "element", "part"), [
    (Notes(refusal=422), "AddNote", "answered 422"),
    (Notes(loses=True), "ListNotes", "listed 0 without it"),
    (Notes(extra={"colour": "red"}), "AddNote", "colour"),
])
def test_a_service_that_differs_from_the_book_is_a_finding(tmp_path: Path, notes: Notes, element: str, part: str) -> None:
    found = told(play(tmp_path, notes))

    assert any(name == element and part in said for _, name, said in found), found


@pytest.mark.parametrize(("old", "new", "part"), [
    ("Answer(201, Note)", "Answer(200, Note)", "answers 200"),
    ("most=12", "most=20", "too long"),
    ('"text is required"\n            source', '"say something"\n            source', "say something"),
    ('"GET /notes"', '"DELETE /notes"', "answered 501"),
])
def test_a_false_claim_of_the_book_is_a_finding(tmp_path: Path, old: str, new: str, part: str) -> None:
    found = told(play(tmp_path, Notes(), with_claim(old, new)))

    assert any(part in said for _, _, said in found), found


def test_only_plays_what_it_names(tmp_path: Path) -> None:
    report = play(tmp_path, Notes(refusal=422), only=("RememberSomething",))

    assert report.counts == {"journeys": [1, 1]}


def test_a_true_layered_book_plays_with_no_finding_and_names_what_never_came_out(tmp_path: Path) -> None:
    report = play(tmp_path, Notes(), LAYERED)

    assert told(report) == [], report.text()
    assert report.counts["journeys"] == [3, 3]
    assert "AddNote: 3 of 3 outcomes to test came out" in report.notes
    assert "ListNotes: 1 of 4 outcomes to test came out" in report.notes
    assert not any("502" in note for note in report.notes)


@pytest.mark.parametrize(("notes", "element", "part"), [
    (Notes(refusal=422), "AddNote", "answered 422"),
    (Notes(loses=True), "ListNotes", "without it"),
    (Notes(extra={"colour": "red"}), "AddNote", "colour"),
    (Notes(hoards=True), "ThrowAway", "assert"),
    (Notes(most=5), "AddNote", "answered 400"),
])
def test_a_service_that_differs_from_a_layered_book_is_a_finding(
    tmp_path: Path, notes: Notes, element: str, part: str,
) -> None:
    found = told(play(tmp_path, notes, LAYERED))

    assert any(name.startswith(element) and part in said for _, name, said in found), found


@pytest.mark.parametrize(("old", "new", "part"), [
    ("Answer(201, id", "Answer(200, id", "answers 200"),
    ("longest=12", "longest=20", "too long"),
    ('"text is required"', '"say something"', "say something"),
    ("notes=read.notes", "papers=read.notes", "papers"),
    ("id=kept.id, text=kept.text", "id=kept.id", "names no text"),
    ('StoredNotes, "absent")', 'StoredNotes, "kept")', "without it"),
])
def test_a_false_claim_of_a_layered_book_is_a_finding(tmp_path: Path, old: str, new: str, part: str) -> None:
    found = told(play(tmp_path, Notes(), with_claim(old, new, LAYERED)))

    assert any(part in said for _, _, said in found), found


def test_a_book_of_resources_on_a_stack_with_no_aws_stand_in_says_they_were_not_compared(tmp_path: Path) -> None:
    resources = {**BOOK, "infra.py": """
        from ostler.book import Resource

        class Notebook(Resource):
            \"\"\"Keeps the notes' files.\"\"\"
            kind = "bucket"
            source = "app/storage.ts::notebook"
        """}

    report = play(tmp_path, Notes(), resources)

    assert told(report) == [], report.text()
    assert any(note.startswith("resources not compared") for note in report.notes), report.text()
