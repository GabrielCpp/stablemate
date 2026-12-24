import pytest

from ostler.book.desktop import accessible
from ostler.servicebook.loading import BookError
from ostler.servicebook.seen import Seen, Sight
from ostler.servicebook.windows import seen_of


def test_a_control_of_a_window_tells_its_hint_and_a_page_that_tells_none_is_refused() -> None:
    close = accessible({"id": "close", "name": "Close", "description": "Close (Esc)", "role": "button", "states": ["enabled"]})
    plain = accessible({"id": "save", "name": "Save", "role": "button", "states": ["enabled"]})
    sight = Sight(seen_of([close, plain], []))

    assert sight.hint("button", "Close") == "Close (Esc)"
    assert sight.hint("button", "Save") == ""
    assert sight.hint("button", "Open") is None
    with pytest.raises(BookError, match="tells no hint"):
        Sight([Seen("button", "Close")]).hint("button", "Close")
