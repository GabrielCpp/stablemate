"""An answer's shape may leave a place blank, written `<what stands there>`, and then any value fits."""

from __future__ import annotations

from typing import Any

import pytest

from ostler.servicebook import Field, Listed, Record
from ostler.servicebook.invariants import _collect_returned
from ostler.servicebook.values import Asked, Fit, Mismatch, fit

SHAPE = {"edited": "<each container, with whether it was edited>", "place": {"id": "<its id>"}, "fields": ()}
BODY = {"edited": [{"id": "A"}], "place": {"id": 7}, "fields": []}


def held(body: Any) -> Any:
    return fit(SHAPE, body, Fit(Asked(None, {}), bool), {})


def test_a_blank_takes_any_value_at_any_depth_and_an_empty_list_is_empty() -> None:
    assert held(BODY) == BODY


@pytest.mark.parametrize(("body", "told"), [
    ({**BODY, "fields": ["one"]}, "gave"),
    ({"place": {"id": 7}, "fields": []}, "gives edited"),
    ({**BODY, "place": {}}, "gives place.id"),
])
def test_what_a_shape_does_say_is_still_held(body: Any, told: str) -> None:
    with pytest.raises(Mismatch, match=told):
        held(body)


class Page(Record):
    """A page, kept once in each language."""
    pageId = Field(str, least=1)
    order = Field(int, required=False)
    language = Field(str, one_of=("fr", "en"))
    unique = ("pageId",)


def by_page(pages: Any) -> Any:
    shape = {"pages": {Page.pageId: {"order": Page.order, "titles": {Page.language: Field(str)}}}}
    return fit(shape, {"pages": pages}, Fit(Asked(None, {}), bool), {})["pages"]


@pytest.mark.parametrize("pages", [{}, {"guide": {"order": 1, "titles": {"fr": "Guide", "en": "Guide"}}, "faq": {"titles": {}}}])
def test_a_field_as_key_holds_any_number_of_entries_to_one_shape(pages: Any) -> None:
    assert by_page(pages) == pages


@pytest.mark.parametrize(("pages", "told"), [
    ([], "answers with an object keyed by pageId"),
    ({"": {"titles": {}}}, "pageId stays from 1"),
    ({"guide": {"order": "first", "titles": {}}}, "order is a int"),
    ({"guide": {"titles": {"fr": 7}}}, "is a str"),
    ({"guide": {"titles": {"de": "Leitfaden"}}}, "language is one of fr, en"),
    ({"guide": {"order": 1}}, r"gives pages\.<pageId>\.titles"),
    ({"guide": {"titles": {}, "author": "Ann"}}, r"names no pages\.<pageId>\.author"),
])
def test_an_entry_under_a_field_is_held_to_its_shape(pages: Any, told: str) -> None:
    with pytest.raises(Mismatch, match=told):
        by_page(pages)


def test_an_answer_keyed_by_a_records_field_reads_that_field() -> None:
    read = set[tuple[type, str]]()
    _collect_returned({"pages": {Page.pageId: {"order": Page.order}}}, set(), set(), read)
    assert read == {(Page, "pageId"), (Page, "order")}


@pytest.mark.parametrize(("shape", "told"), [(Listed(Field(str), null=True), []), (Field(str, null=True), None)])
def test_a_null_stands_where_the_book_says_it_may(shape: Any, told: Any) -> None:
    use = Fit(Asked(None, {}), bool)

    assert fit({"files": shape}, {"files": None}, use, {}) == {"files": told}
    with pytest.raises(Mismatch, match="gives files"):
        fit({"files": shape}, {}, use, {})


@pytest.mark.parametrize("shape", [Listed(Field(str)), Listed(Field(str), required=False), Field(str), Field(str, required=False)])
def test_a_null_the_book_does_not_state_is_refused(shape: Any) -> None:
    with pytest.raises(Mismatch):
        fit({"files": shape}, {"files": None}, Fit(Asked(None, {}), bool), {})
