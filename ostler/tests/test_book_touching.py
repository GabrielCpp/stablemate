from __future__ import annotations

from book_fakes import shelf_book
from ostler.book.journey import Journey
from ostler.book.touching import touches
from test_book_landing import Go, Heard


class FollowsTheLink(Journey):
    """Follows the link off the home page."""

    def steps(self, today):
        yield Go()


def test_a_journey_is_selected_by_a_named_interaction_that_carries_no_action():
    book = shelf_book(journeys=(FollowsTheLink,))

    assert touches(book, FollowsTheLink, frozenset({"Go"}))
    assert not touches(book, FollowsTheLink, frozenset({Heard.__name__}))
