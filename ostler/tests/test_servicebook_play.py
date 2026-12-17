"""A play of a book in the new form: a true book gives no finding, and each false claim gives one."""

from __future__ import annotations

from pathlib import Path

import pytest

from servicebook_desk import BOOK, MODULE, Notes, alone, desk_stack, lay, served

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


def with_claim(old: str, new: str) -> dict[str, str]:
    changed = {name: text.replace(old, new) for name, text in BOOK.items()}
    assert changed != BOOK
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
