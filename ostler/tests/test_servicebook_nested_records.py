"""A record may hold another record, and a field may go by any name."""

from __future__ import annotations

import pytest
from ostler.servicebook import Field, Record
from ostler.servicebook.states import mismatch
from ostler.servicebook.values import Asked, Fit, Mismatch, fit


class Author(Record):
    """Who wrote the words."""

    name = Field(str)


class Draft(Record):
    """Words somebody left, and what came of them."""

    author = Field(Author)
    result = Field(dict)


def told(author: object) -> Draft:
    return fit(Draft, {"author": author, "result": {}}, Fit(Asked(None, {}), lambda _: True), {})


def test_a_record_may_hold_a_field_named_result() -> None:
    assert mismatch(Draft) is None


def test_a_record_inside_a_record_comes_back_as_that_record() -> None:
    assert told({"name": "ana"}).author == Author(name="ana")


@pytest.mark.parametrize("author", ["ana", {}, {"name": 3}, {"name": "ana", "phone": "555"}])
def test_a_wrong_record_inside_a_record_does_not_fit(author: object) -> None:
    with pytest.raises(Mismatch):
        told(author)
