"""The cases a book declares, listed whole or for one change, with nothing running."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from servicebook_desk import BOOK, MODULE, alone, lay

from ostler.book.cli import main
from ostler.servicebook.states import Matches, Newest, OneOf, Option, Outcome, Setting, Text, Value, Whole
from ostler.servicebook.words import Field, Record

CASES = {
    "service.py": BOOK["service.py"],
    "model.py": """
        from ostler.book import Actor, Field, Record, Resource

        writer = Actor("writer", about="Somebody who writes.")

        class Note(Record):
            \"\"\"Something somebody wants to remember.\"\"\"
            id = Field(str, least=1)
            read_by = "ListNotes"

        class Drawer(Resource):
            \"\"\"Keeps the notes.\"\"\"
            kind = "table"
        """,
    "notes.py": """
        from ostler.book import Action, Answer, Endpoint, From, Newest, OneOf
        from .model import Drawer, Note, writer

        class ReadNotes(Action):
            \"\"\"Reads the newest notes.\"\"\"
            door = OneOf("open", "shut", alone="the keeper's choice", code="app/notes.py::door")
            stored = Newest(Note, of=Drawer, most=2, code="app/notes.py::listed")
            source = "app/notes.py::answer"
            def result(door, stored):
                if door == "shut":
                    return Answer(403, "shut")
                if stored == "unreachable":
                    return Answer(502, "no notes")
                return Answer(200, notes=stored)

        class ListNotes(Endpoint):
            \"\"\"Lists every note.\"\"\"
            route = "GET /notes"
            by = writer
            does = ReadNotes
            source = "app/notes.py::answer"

        class Copy(Endpoint):
            \"\"\"Passes the list on, and the last one when the list does not answer.\"\"\"
            route = "GET /copy"
            by = writer
            notes = From(ListNotes, "unreachable", code="app/notes.py::fetch")
            last = OneOf("none", "one", alone="what it read before", code="app/notes.py::remember")
            source = "app/notes.py::fetch"
            def result(notes, last):
                if notes == "unreachable":
                    return Answer(200, "the last list") if last == "one" else Answer(502, "nothing yet")
                return notes
        """,
}
CODE = '''
class Shelf:
    def listed(self):
        return newest(2)


def newest(most):
    return []


def door():
    return True


def answer():
    return door() and Shelf().listed()


def fetch():
    return answer() or remember()


def remember():
    return None


def lonely():
    return None
'''


def git(code: Path, *words: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=desk", "-c", "user.email=desk@example.com", *words], cwd=code, check=True, timeout=60)


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    artifacts, code = tmp_path / "artifacts", tmp_path / "desk"
    lay(artifacts, CASES)
    (code / "app").mkdir(parents=True)
    (code / "app" / "notes.py").write_text(CODE, encoding="utf-8")
    git(code, "init", "-q")
    git(code, "add", ".")
    git(code, "commit", "-qm", "chore: start")
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(artifacts))
    monkeypatch.chdir(code)
    with alone():
        yield artifacts


def told(capsys: pytest.CaptureFixture[str]) -> str:
    return capsys.readouterr().out


def rows(text: str, name: str) -> list[list[str]]:
    """The table under one element, each row as its cells."""
    block = next(part for part in text.split("\n\n") if part.startswith(f"{name}  "))
    return [[cell.strip() for cell in line.split("  ") if cell.strip()] for line in block.splitlines()[1:]]


def test_every_combination_is_listed_and_the_same_outcomes_fold_into_one_row(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", MODULE]) == 0

    assert rows(told(capsys), "ListNotes") == [
        ["door", "stored", "what comes out"],
        ["open", "some", "200 (notes some)"],
        ["open", "none", "200 (notes none)"],
        ["open", "2", "200 (notes 2)"],
        ["open", "3, the oldest cut", "200 (notes 3, the oldest cut)"],
        ["open", "unreachable", "502, no notes"],
        ["shut", "any", "403, shut"],
    ]


def test_a_changed_method_varies_only_what_names_it_in_every_element_that_takes_its_outcome(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", "--changed", "app/notes.py::Shelf.listed", "--app", "."]) == 0

    text = told(capsys)
    for name, held in (("ListNotes", "held: door open"), ("Copy", "held: notes answered, door open, last none")):
        told_of = rows(text, name)
        assert told_of[0] == [held]
        assert [row[0] for row in told_of[2:]] == ["some", "none", "2", "3, the oldest cut", "unreachable"]


def test_a_function_no_declaration_names_lands_on_the_nearest_one_that_calls_it(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", "--changed", "app/notes.py::newest", "--app", "."]) == 0

    assert rows(told(capsys), "ListNotes")[0] == ["held: door open"]


def test_a_change_that_shows_only_beside_another_value_is_listed_with_it(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", "--changed", "app/notes.py::remember", "--app", "."]) == 0

    text = told(capsys)
    assert "ListNotes" not in text
    assert rows(text, "Copy")[1:] == [
        ["notes", "last", "what comes out"],
        ["answered", "any", "200 (notes some)"],
        ["unreachable", "none", "502, nothing yet"],
        ["unreachable", "one", "200, the last list"],
    ]


def test_a_change_that_never_shows_names_the_element_and_lists_no_case(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dull = CASES["notes.py"].replace('if door == "shut":', 'if door == "shut" and False:')
    lay(root, {"notes.py": dull})

    assert main(["cases", "--changed", "app/notes.py::door", "--app", "."]) == 0

    assert capsys.readouterr().out.strip() == "reached, and the same whatever the change: ListNotes, Copy"


@pytest.mark.parametrize("changed", ["Drawer", "Note"])
def test_a_change_of_the_table_or_of_the_record_reaches_what_reads_it(
    root: Path, capsys: pytest.CaptureFixture[str], changed: str) -> None:
    assert main(["cases", "--changed", changed, "--app", "."]) == 0

    assert [row[0] for row in rows(told(capsys), "ListNotes")[2:]] == ["some", "none", "2", "3, the oldest cut", "unreachable"]


def test_a_change_no_declaration_reaches_is_named_and_fails(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", "--changed", "app/notes.py::lonely", "--app", "."]) == 1

    assert "no declaration names app/notes.py::lonely" in capsys.readouterr().out


def test_the_code_changed_since_a_commit_is_read_from_git(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file = Path("app/notes.py")
    file.write_text(CODE.replace("return newest(2)", "return newest(3)"), encoding="utf-8")
    git(Path.cwd(), "commit", "-qam", "feat: one more")

    assert main(["cases", "--since", "HEAD~1", "--app", "."]) == 0

    assert rows(told(capsys), "ListNotes")[0] == ["held: door open"]


@pytest.mark.parametrize(("old", "new", "why"), [
    ("def result(door, stored):", "def result(door):", "stored"),
    ('door == "shut"', 'door == "closed"', "closed"),
])
def test_a_result_that_does_not_fit_its_declarations_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], old: str, new: str, why: str) -> None:
    lay(root, {"notes.py": CASES["notes.py"].replace(old, new)})

    assert main(["cases", MODULE]) == 2
    assert why in capsys.readouterr().err


def test_check_refuses_a_declaration_with_no_link_and_no_reason(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lay(root, {"notes.py": CASES["notes.py"].replace('alone="the keeper\'s choice", ', "")})

    assert main(["check", MODULE, "--app", "."]) == 1
    assert "door" in capsys.readouterr().out


def test_a_play_of_declared_cases_is_refused_and_points_to_the_list(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", MODULE]) == 2
    assert f"ostler book cases {MODULE}" in capsys.readouterr().err


def test_free_text_and_numbers_are_tried_only_around_their_limits() -> None:
    assert Text(longest=12).samples == {"longest": ("12 characters",), "too long": ("13 characters",)}
    assert Whole(least=1, most=9).samples == {"given": ("1", "9"), "too low": ("0",), "too high": ("10",)}


def test_what_the_caller_may_leave_out_is_normally_left_out_only_when_it_has_a_default() -> None:
    assert Option("--order").names == ("given", "empty", "missing")
    assert Setting("BUS", default="main").names == ("missing", "given", "empty")


def test_a_filter_is_linked_to_the_record_whose_field_it_reads() -> None:
    class Page(Record):
        kind = Field(str)

    assert Matches(Page.kind).of is Page
    assert Newest(Page, of=Page, most=5).names[2:4] == ("5", "6, the oldest cut")


def test_a_value_refuses_a_comparison_with_a_name_nobody_declared() -> None:
    door = Value(OneOf("open", "shut"), "open")

    assert door == "open"
    assert door != "shut"
    with pytest.raises(Exception, match="ajar"):
        assert door == "ajar"


def test_an_outcome_has_no_field_it_does_not_give() -> None:
    with pytest.raises(ValueError, match="no notes"):
        _ = Outcome().notes
