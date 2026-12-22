"""A play holds a typed endpoint's refusals to the request that earned them."""

from __future__ import annotations

from collections.abc import Iterator
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest

from servicebook_desk import BOOK, MODULE, alone, lay

from ostler.servicebook.judging import Account
from ostler.servicebook.loading import Library
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.values import Asked, Mismatch
from ostler.servicebook.wire import Said

PAGES = """
from enum import StrEnum
from typing import Literal, assert_never

from ostler.servicebook import Action, Actor, Answer, Condition, Endpoint, Field, From, Gives, Record, Resource, State, Validate, Writes

writer = Actor("writer")


class Page(Record):
    \"\"\"A page of the notebook.\"\"\"
    id = Field(str, least=1)
    text = Field(str, least=1, most=12)
    lines = Field(int, least=1)
    comment = Field(str, required=False)


class Shelf(Resource):
    \"\"\"Where the pages are kept.\"\"\"


class Pages(State[Page, Shelf]):
    \"\"\"The pages kept so far.\"\"\"

    class Value(StrEnum):
        ABSENT = "absent"
        KEPT = "kept"


class NoText(Gives):
    pass


class NoLines(Gives):
    pass


class SamePage(Gives):
    pass


class PageKept(Gives):
    pass


class KeepPage(Action):
    \"\"\"Keeps one more page.\"\"\"
    checked = Validate({"text": Page.text, "lines": Page.lines}, refused=NoText(), by_field={"lines": NoLines()}, code="app/notes.py::check")
    earlier: Literal["none", "one like it"] = Condition({"none": Pages, "one like it": Pages}, code="app/notes.py::check")
    source = "app/notes.py::add"

    def result(self) -> NoText | NoLines | SamePage | tuple[PageKept, Writes]:
        if self.earlier == "one like it":
            return SamePage()
        return PageKept(), Writes(Pages, Pages.Value.KEPT)


class Kept(Answer, code=201):
    page: type[Page] = Page


class Refused(Answer, code=422):
    field: str = ""


class Conflict(Answer, code=409):
    pass


class AddPage(Endpoint):
    \"\"\"Adds a page.\"\"\"
    route = "POST /pages"
    by = writer
    takes = {"text": Page.text, "lines": Page.lines}
    kept: NoText | NoLines | SamePage | PageKept = From(KeepPage)
    source = "app/notes.py::add"

    def result(self) -> Kept | Refused | Conflict:
        match self.kept:
            case NoText():
                return Refused(field="text")
            case NoLines():
                return Refused(field="lines")
            case SamePage():
                return Conflict()
            case PageKept():
                return Kept()
            case _:
                assert_never(self.kept)
"""
GOOD = {"text": "buy milk", "lines": 2}
PAGE = {"id": "p-1", **GOOD}


@pytest.fixture
def pages(tmp_path: Path) -> Iterator[tuple[Outcomes, Any]]:
    yield from opened(tmp_path, PAGES)


@pytest.fixture
def bare_pages(tmp_path: Path) -> Iterator[tuple[Outcomes, Any]]:
    yield from opened(tmp_path, PAGES.replace("class Kept(Answer, code=201):\n    page: type[Page] = Page", "class Kept(Answer, code=201, shape=Page):\n    pass"))


def opened(tmp_path: Path, pages: str) -> Iterator[tuple[Outcomes, Any]]:
    service = BOOK["service.py"].replace('app="app",', 'app="app", format=1,')
    with alone():
        lay(tmp_path, {**BOOK, "service.py": service, "pages.py": pages})
        library = Library(tmp_path)
        library.book(MODULE)
        yield Outcomes(library), import_module(f"{MODULE}.pages")


def hold(pages: tuple[Outcomes, Any], sent: dict[str, Any], code: int, data: Any, expect: str | None = None) -> Any:
    outcomes, book = pages
    return outcomes.hold(book.AddPage, Asked(Account(book.writer, None), sent), Said(code, "", data), expect=expect, strict=True).view


@pytest.mark.parametrize(("sent", "field"), [
    ({**GOOD, "text": ""}, "text"),
    ({**GOOD, "text": "a page far too long"}, "text"),
    ({"lines": 2}, "text"),
    ({**GOOD, "lines": 0}, "lines"),
    ({**GOOD, "lines": "two"}, "lines"),
])
def test_a_request_that_breaks_a_limit_is_refused_for_that_limit(pages: tuple[Outcomes, Any], sent: dict[str, Any], field: str) -> None:
    assert hold(pages, sent, 422, {"field": field}).code == 422
    with pytest.raises(Mismatch):
        hold(pages, sent, 422, {"field": "another"})
    with pytest.raises(Mismatch):
        hold(pages, sent, 201, {"page": PAGE})


def test_a_request_within_its_limits_is_not_refused_for_one(pages: tuple[Outcomes, Any]) -> None:
    assert hold(pages, GOOD, 201, {"page": PAGE}).code == 201
    with pytest.raises(Mismatch):
        hold(pages, GOOD, 422, {"field": "text"})


def test_a_journey_may_name_a_refusal_that_rests_on_an_earlier_record(pages: tuple[Outcomes, Any]) -> None:
    assert hold(pages, GOOD, 409, {}, expect="Conflict").code == 409
    with pytest.raises(Mismatch):
        hold(pages, GOOD, 201, {"page": PAGE}, expect="Conflict")


@pytest.mark.parametrize("comment", [{}, {"comment": "for later"}])
def test_a_reply_may_leave_out_a_field_that_is_not_required(pages: tuple[Outcomes, Any], comment: dict[str, str]) -> None:
    assert hold(pages, GOOD, 201, {"page": {**PAGE, **comment}}).code == 201


def test_a_reply_may_not_leave_out_a_required_field(pages: tuple[Outcomes, Any]) -> None:
    with pytest.raises(Mismatch):
        hold(pages, GOOD, 201, {"page": {"id": "p-1", "text": "buy milk"}})


def test_a_reply_that_is_the_record_itself_tells_the_play_every_field_of_it(bare_pages: tuple[Outcomes, Any]) -> None:
    outcomes, book = bare_pages
    met = outcomes.hold(book.AddPage, Asked(Account(book.writer, None), GOOD), Said(201, "", PAGE), strict=True)
    assert [made.record.known() for made in met.made] == [PAGE]


def test_a_reply_that_is_a_record_with_one_field_more_is_held_to_both(tmp_path: Path) -> None:
    kept = "class Kept(Answer, code=201, shape=Page):\n    mine: bool = True"
    for book in opened(tmp_path, PAGES.replace("class Kept(Answer, code=201):\n    page: type[Page] = Page", kept)):
        assert hold(book, GOOD, 201, {**PAGE, "mine": True}).mine is True
        with pytest.raises(Mismatch, match="gives mine"):
            hold(book, GOOD, 201, PAGE)
        with pytest.raises(Mismatch):
            hold(book, GOOD, 201, {"id": "p-1", "mine": True})
