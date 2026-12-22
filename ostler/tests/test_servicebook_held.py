"""What a window's group holds is told by the window's own tree."""

from __future__ import annotations

from ostler.book.desktop import Accessible
from ostler.servicebook import words
from ostler.servicebook.seen import placed
from ostler.servicebook.windows import seen_of


def test_a_row_scrolled_half_out_of_its_list_is_still_in_it_and_one_drawn_over_it_is_not() -> None:
    backlog = Accessible("1", ("Backlog",), "list", (0, 100, 50, 200), True, "", path=(0, 1))
    cut = Accessible("2", ("12 issues",), "label", (10, 90, 40, 110), True, "", path=(0, 1, 3, 0))
    over = Accessible("3", ("90 issues",), "label", (10, 150, 40, 160), True, "", path=(0, 12, 0))
    seen = seen_of([backlog, cut, over], [])
    inside, loose = words.Part("text", "{count} issues", inside=words.Part("list", "Backlog")), words.Part("text", "90 issues")

    assert [each.name for each in placed(inside, seen)] == ["12 issues"]
    assert [each.name for each in placed(loose, seen, [inside])] == ["90 issues"]


def test_a_list_box_goes_by_the_role_a_book_names() -> None:
    assert [each.role for each in seen_of([Accessible("1", ("Offers",), "list box", (0, 0, 9, 9), True, "")], [])] == ["listbox"]
