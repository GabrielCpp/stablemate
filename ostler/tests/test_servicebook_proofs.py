"""The proof a request carries: the one its entry says the service reads."""

from __future__ import annotations

from base64 import b64decode
from pathlib import Path

import pytest

from servicebook_desk import BOOK, MODULE, Notes, alone, desk_stack, lay, served

from ostler.servicebook.checking import check
from ostler.servicebook.commands import play_on
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.report import Report

ENTRY = 'Entry("api", "http", address="notes")'
BASIC = 'Entry("api", "http", address="notes", proof=Basic("email", "token"))'
TOLD = 'told={"email": "ana@example.com", "token": "t:1"}'


def basic(told: str = TOLD, entry: str = BASIC) -> dict[str, str]:
    return {
        **BOOK,
        "service.py": BOOK["service.py"].replace("import Entry", "import Basic, Entry").replace(ENTRY, entry),
        "model.py": BOOK["model.py"].replace('writer = Actor("writer")', f'writer = Actor("writer", {told})'),
    }


def play(root: Path, files: dict[str, str], notes: Notes) -> Report:
    lay(root, files)
    with alone(), served(notes) as address:
        library = Library(root)
        return play_on(desk_stack(root, address), library, library.book(MODULE), ())


def test_an_entry_that_reads_basic_gets_the_two_values_its_actor_is_told(tmp_path: Path) -> None:
    notes = Notes()

    play(tmp_path, basic(), notes)

    sent = {b64decode(each["Authorization"].removeprefix("Basic ")).decode() for each in notes.headers if "Authorization" in each}
    assert "ana@example.com:t:1" in sent


def test_an_actor_told_only_one_of_the_two_values_is_refused(tmp_path: Path) -> None:
    with pytest.raises(BookError, match="writer is told no token"):
        play(tmp_path, basic('told={"email": "ana@example.com"}'), Notes())


def test_an_actor_told_neither_value_sends_no_proof(tmp_path: Path) -> None:
    notes = Notes()

    play(tmp_path, basic('told={"nickname": "Ana"}'), notes)

    assert notes.headers
    assert all("Authorization" not in each for each in notes.headers)


def test_a_wrong_proof_is_tried_in_the_scheme_the_entry_reads(tmp_path: Path) -> None:
    notes = Notes()

    play(tmp_path, basic(), notes)

    sent = [each["Authorization"] for each in notes.headers if "Authorization" in each]
    assert "not-a-proof:not-a-proof" in {b64decode(each.removeprefix("Basic ")).decode() for each in sent}


def test_a_check_refuses_a_proof_on_an_entry_that_carries_none(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lay(tmp_path, basic(entry=BASIC.replace('"http"', '"page"')))
    with alone():
        library = Library(tmp_path)
        check(library, library.book(MODULE), lambda *_: desk_stack(tmp_path, ""), None)

    assert "the entry api states a proof, and a page entry carries none" in capsys.readouterr().out
