"""A dialog drawn over a screen: its cases show the parts beneath it, and each of them is held like its own."""

from __future__ import annotations

from typing import Any, cast

import pytest

from ostler.servicebook import Part, Screen, Shows
from ostler.servicebook.seen import parts_of
from ostler.servicebook.pages import Open, Pages
from ostler.servicebook.seen import Seen, hold_claims
from ostler.servicebook.values import Mismatch, View


class Board(Screen):
    """The board of orders."""

    settings = Part("button", "Settings")
    title = Part("heading", "Orders")
    source = "board"


class NewOrder(Screen):
    """The dialog that writes an order, over the board."""

    dialog = Part("dialog", "New order")
    create = Part("button", "Create")
    source = "new_order"


OVER = [Seen("dialog", "New order"), Seen("button", "Create")]
BENEATH = [Seen("button", "Settings"), Seen("heading", "Orders")]
CASE = Shows(Board.settings, Board.title, NewOrder.dialog, NewOrder.create)


def held(case: Shows, seen: list[Seen]) -> None:
    pages = Pages(cast(Any, None))
    pages._shows(Open(cast(Any, None), None), NewOrder, case, seen, View(None, ""), {}, [])


def test_a_dialog_that_shows_what_is_beneath_it_passes_when_both_are_there() -> None:
    held(CASE, [*BENEATH, *OVER])

    assert {part.called for part in parts_of(CASE, NewOrder)} == {"Settings", "Orders", "New order", "Create"}


@pytest.mark.parametrize(("case", "seen", "says"), [
    (CASE, [BENEATH[0], *OVER], 'shows heading "Orders"'),
    (Shows(Board.title, NewOrder.dialog, NewOrder.create), [*BENEATH, *OVER], 'names no button "Settings"'),
], ids=["a part beneath that is gone", "a part beneath that no case shows"])
def test_a_part_beneath_a_dialog_is_held_like_the_dialogs_own(case: Shows, seen: list[Seen], says: str) -> None:
    with pytest.raises(Mismatch) as missed:
        held(case, seen)

    assert says in str(missed.value)


def test_a_part_with_no_name_is_not_held_against_the_control_a_claim_names() -> None:
    anything, bold = Part("button"), Part("button", "Bold")
    due, case = [anything, bold], Shows(anything, bold, pressed=bold)

    hold_claims(case, due, [Seen("button", "Bold", states=frozenset({"pressed"})), Seen("button", "Print")])
    with pytest.raises(Mismatch):
        hold_claims(case, due, [Seen("button", name, states=frozenset({"pressed"})) for name in ("Bold", "Print")])


def test_every_control_a_screen_leaves_unnamed_is_told_at_once() -> None:
    with pytest.raises(Mismatch) as missed:
        held(Shows(NewOrder.dialog, NewOrder.create), [*BENEATH, *OVER])

    assert 'no button "Settings", no heading "Orders"' in str(missed.value)


def test_a_wrong_screen_is_told_to_its_last_part() -> None:
    rows = [Seen("button", f"Open order number {each}") for each in range(20)]
    with pytest.raises(Mismatch) as missed:
        held(CASE, [*rows, Seen("alert", "Orders could not be saved")])

    assert 'alert "Orders could not be saved"' in missed.value.service
