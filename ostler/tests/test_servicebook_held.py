"""What a window's group holds is told by the window's own tree."""

from __future__ import annotations

from pathlib import Path

import pytest
from ostler.book.desktop import Accessible
from ostler.book.nodes import Node
from ostler.servicebook import words
from ostler.servicebook.seen import placed, stands_in
from ostler.servicebook.windows import seen_of
from test_servicebook_windows import Window, player_with, root  # noqa: F401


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


def test_a_text_named_outside_a_list_leaves_the_same_text_inside_it_to_the_list() -> None:
    backlog = Accessible("1", ("Backlog",), "list", (0, 100, 50, 200), True, "", path=(0, 1))
    total = Accessible("2", ("0 issues",), "label", (10, 10, 40, 20), True, "", path=(0, 0))
    section = Accessible("3", ("0 issues",), "label", (10, 110, 40, 120), True, "", path=(0, 1, 0))
    inside, loose = words.Part("text", "{count} issues", inside=words.Part("list", "Backlog")), words.Part("text", "0 issues")

    assert stands_in(inside, [inside, loose], seen_of([backlog, total, section], []))
    assert not stands_in(loose, [inside, loose], seen_of([backlog, section], []))


class Offering(Window):
    """The notes window with its notes in a list box."""

    def nodes(self) -> list[Node]:
        return [*super().nodes(), Accessible("offers", ("Offers",), "list box", (0, 0, 1, 1), True, "")]


def test_a_window_asks_no_book_to_name_the_box_its_options_stand_in(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    window = Offering()
    played, elements, writer = player_with(root, window, monkeypatch)

    played.perform(elements["SaveNote"], writer, {"title": "Milk"})

    assert window.acted == ["typed Milk into Title", "pressed Save"]
