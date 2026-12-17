"""The cases a book declares, listed whole or for one change, with nothing running."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from servicebook_desk import MODULE
from servicebook_notes import CODE, changed_in, git, opened, rows, told

from ostler.book.cli import main
from ostler.servicebook.cases import APART, address_of
from ostler.servicebook.states import Matches, Newest, OneOf, Option, Outcome, Setting, Text, Value, Whole
from ostler.servicebook.words import Field, Part, Record, Rpc, Screen


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    with opened(tmp_path, monkeypatch) as artifacts:
        yield artifacts


def test_every_combination_is_listed_and_the_same_outcomes_fold_into_one_row(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", MODULE]) == 0

    assert rows(told(capsys), "ListNotes") == [
        ["door", "key", "stored", "what comes out"],
        ["open", "at hand", "some", "200 (notes some)"],
        ["open", "at hand", "none", "200 (notes none)"],
        ["open", "at hand", "2", "200 (notes 2)"],
        ["open", "at hand", "3, the oldest cut", "200 (notes 3, the oldest cut)"],
        ["open", "put away", "some", "200 (notes some); writes Key, at hand"],
        ["open", "put away", "none", "200 (notes none); writes Key, at hand"],
        ["open", "put away", "2", "200 (notes 2); writes Key, at hand"],
        ["open", "put away", "3, the oldest cut", "200 (notes 3, the oldest cut); writes Key, at hand"],
        ["shut", "any", "any", "403, shut"],
        [APART],
        ["open", "at hand", "unreachable", "502, no notes"],
        ["open", "put away", "unreachable", "502, no notes; writes Key, at hand"],
    ]


def test_a_changed_method_varies_only_what_names_it_in_every_element_that_takes_its_outcome(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", "--changed", "app/notes.py::Shelf.listed", "--app", "."]) == 0

    text = told(capsys)
    for name, held in (("ListNotes", "held: door open, key at hand"), ("Copy", "held: notes answered, door open, key at hand, last none")):
        told_of = rows(text, name)
        assert told_of[0] == [held]
        assert [row[0] for row in told_of[2:]] == ["some", "none", "2", "3, the oldest cut", APART, "unreachable"]


def test_a_function_no_declaration_names_lands_on_the_nearest_one_that_calls_it(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", "--changed", "app/notes.py::newest", "--app", "."]) == 0

    assert rows(told(capsys), "ListNotes")[0] == ["held: door open, key at hand"]


def test_a_change_that_shows_only_beside_another_value_is_listed_with_it(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", "--changed", "app/notes.py::remember", "--app", "."]) == 0

    text = told(capsys)
    assert "ListNotes" not in text
    assert rows(text, "Copy")[1:] == [
        ["notes", "last", "what comes out"],
        ["answered", "any", "200 (notes some)"],
        [APART],
        ["unreachable", "none", "502, nothing yet"],
        ["unreachable", "one", "200, the last list"],
    ]


def test_a_change_that_never_shows_names_the_element_and_lists_no_case(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    changed_in(root, "business/notes.py", 'Gives("open"), Writes(Key, "at hand")', 'Gives("open")')

    assert main(["cases", "--changed", "app/notes.py::lock", "--app", "."]) == 0

    assert capsys.readouterr().out.strip() == "reached, and the same whatever the change: ListNotes, WriteNote, Copy"


def test_a_change_no_declaration_reaches_is_named_and_fails(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", "--changed", "app/notes.py::lonely", "--app", "."]) == 1

    assert "no declaration names app/notes.py::lonely" in capsys.readouterr().out


def test_the_code_changed_since_a_commit_is_read_from_git(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file = Path("app/notes.py")
    file.write_text(CODE.replace("return newest(2)", "return newest(3)"), encoding="utf-8")
    git(Path.cwd(), "commit", "-qam", "feat: one more")

    assert main(["cases", "--since", "HEAD~1", "--app", "."]) == 0

    assert rows(told(capsys), "ListNotes")[0] == ["held: door open, key at hand"]


@pytest.mark.parametrize(("old", "new", "why"), [
    ("def result(drawer, stored):", "def result(drawer):", "stored"),
    ('door == "shut"', 'door == "closed"', "closed"),
])
def test_a_result_that_does_not_fit_its_declarations_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], old: str, new: str, why: str) -> None:
    changed_in(root, "business/notes.py", old, new)

    assert main(["cases", MODULE]) == 2
    assert why in capsys.readouterr().err


def test_check_refuses_a_declaration_with_no_link_and_no_reason(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    changed_in(root, "business/notes.py", 'alone="the keeper\'s choice", ', "")

    assert main(["check", MODULE, "--app", "."]) == 1
    assert "door" in capsys.readouterr().out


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
    assert Newest(Page, "unreachable", most=5).names[2:] == ("5", "6, the oldest cut", "unreachable")
    assert Matches(Page.kind, default="every kind").names[0] == "every kind"


def test_a_value_refuses_a_comparison_with_a_name_nobody_declared() -> None:
    door = Value(OneOf("open", "shut"), "open")

    assert door == "open"
    assert door != "shut"
    with pytest.raises(Exception, match="ajar"):
        assert door == "ajar"


def test_an_outcome_has_no_field_it_does_not_give() -> None:
    with pytest.raises(ValueError, match="no notes"):
        _ = Outcome().notes


class Profile(Screen):
    path = "/profile"
    typed = Part("textbox", "confirmation input")


class CreateTicket(Rpc):
    method = "tickets.v1.Tickets/CreateTicket"


@pytest.mark.parametrize(("element", "address"), [(Profile, "/profile"), (CreateTicket, "tickets.v1.Tickets/CreateTicket")])
def test_an_element_is_listed_at_the_address_its_kind_names_whatever_its_parts_are_called(element: type, address: str) -> None:
    assert address_of(element) == address
