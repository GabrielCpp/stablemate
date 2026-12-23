import pytest

from ostler.book.desktop import Accessible
from ostler.servicebook.loading import BookError
from ostler.servicebook.seen import Sight
from ostler.servicebook.windows import seen_of


def test_two_controls_that_carry_one_id_are_named_and_a_page_that_tells_no_id_answers_nothing() -> None:
    first, second, other, none = (Accessible(each, ("Close",), "button", (0, 0, 1, 1), True, "", (), "button", frozenset())
                                  for each in ("close", "close", "open", ""))

    assert Sight(seen_of([first, second, other, none], [])).shared_ids == ["close"]
    assert Sight(seen_of([first, other, none, none], [])).shared_ids == []
    with pytest.raises(BookError, match="tells no accessibility id"):
        _ = Sight(seen_of([none], [])).shared_ids
