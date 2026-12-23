"""Where the parts of a screen sit, read from a real page and from the boxes of a desktop window."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, cast

import pytest
from ostler.servicebook import Above, LeftOf, Over, Part, Screen, Shows, Viewport
from ostler.servicebook.browsing import Open
from ostler.servicebook.layout import InWindow, OnPage
from ostler.servicebook.loading import BookError
from ostler.servicebook.seen import Seen
from ostler.servicebook.values import Mismatch

PAGE = """<!doctype html><style>body{margin:0} nav{float:left;width:200px;height:300px} main{margin-left:200px;height:300px}
table{width:100%} @media (max-width:600px){nav{float:none;width:auto;height:50px} main{margin-left:0} table{width:700px}}
[role=dialog]{position:fixed;left:100px;top:100px;width:200px;height:100px}</style>
<nav aria-label="Menu">m</nav><main aria-label="Notes">n</main><div role="dialog" aria-label="New note">d</div>TABLE"""
WIDE, NARROW = Viewport("desktop", 1280, 800), Viewport("phone", 390, 844)


class Board(Screen):
    """A board of notes."""

    path = "/"
    menu = Part("navigation", "Menu")
    notes = Part("main", "Notes")
    dialog = Part("dialog", "New note")


DUE = [Board.menu, Board.notes, Board.dialog]


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        opened = driver.chromium.launch()
        yield opened
        opened.close()


def opened(browser: Any, viewport: Viewport, table: str = "") -> Open:
    page = browser.new_page(viewport={"width": viewport.width, "height": viewport.height})
    page.set_content(PAGE.replace("TABLE", table))
    return Open(cast(Any, None), page, viewport=viewport)


@pytest.mark.parametrize(("viewport", "place", "wrong"), [
    (WIDE, LeftOf(Board.menu, Board.notes), Above(Board.menu, Board.notes)),
    (NARROW, Above(Board.menu, Board.notes), LeftOf(Board.menu, Board.notes)),
    (WIDE, Over(Board.dialog, Board.notes), Over(Board.menu, Board.notes)),
])
def test_a_page_is_held_to_where_its_parts_sit_at_the_width_the_book_states(
    browser: Any, viewport: Viewport, place: Any, wrong: Any
) -> None:
    window = opened(browser, viewport)
    OnPage().hold(window, Shows(*DUE, layout=[place]), DUE, [])
    with pytest.raises(Mismatch, match=wrong.told):
        OnPage().hold(window, Shows(*DUE, layout=[wrong]), DUE, [])


TEXTS = """<div style="clear:both"><div role="alert"><b>Not saved.</b><span>Try again</span></div>
<p>12 notes are <i>kept</i> here</p><p>Nothing else</p></div>"""


class Told(Screen):
    """A board that says in words what became of its notes."""

    path = "/"
    failed = Part("alert", "Not saved. Try again")
    kept = Part("paragraph", "{count:number} notes are kept here")
    gone = Part("paragraph", "Nothing")


def test_a_part_told_by_its_text_is_placed_where_the_text_stands(browser: Any) -> None:
    window, due = opened(browser, WIDE, TEXTS), [Told.failed, Told.kept, Told.gone]
    OnPage().hold(window, Shows(*due, layout=[Above(Told.failed, Told.kept)]), due, [])
    with pytest.raises(Mismatch, match="showed them at"):
        OnPage().hold(window, Shows(*due, layout=[Above(Told.kept, Told.failed)]), due, [])
    with pytest.raises(Mismatch, match="showed no place for gone"):
        OnPage().hold(window, Shows(*due, layout=[Above(Told.failed, Told.gone)]), due, [])


def test_a_page_wider_than_the_width_the_book_states_is_refused_there_and_nowhere_else(browser: Any) -> None:
    table = "<table><tr><td>wide</td></tr></table>"
    OnPage().fits(opened(browser, WIDE, table))
    with pytest.raises(Mismatch, match="fits phone, 390 pixels wide.*700 pixels wide"):
        OnPage().fits(opened(browser, NARROW, table))


def test_a_window_is_held_by_the_boxes_its_tree_gives() -> None:
    seen = [Seen("navigation", "Menu", box=(0, 0, 200, 600)), Seen("main", "Notes", box=(200, 0, 900, 600))]
    due, window = [Board.menu, Board.notes], cast(Any, None)
    InWindow().hold(window, Shows(*due, layout=[LeftOf(Board.menu, Board.notes)]), due, seen)
    with pytest.raises(Mismatch, match="0,0 to 200,600 and 200,0 to 900,600"):
        InWindow().hold(window, Shows(*due, layout=[Over(Board.menu, Board.notes)]), due, seen)


def test_a_book_that_places_a_part_it_does_not_show_is_told_so() -> None:
    with pytest.raises(BookError, match="places dialog and does not show it"):
        InWindow().hold(cast(Any, None), Shows(Board.notes, layout=[Over(Board.dialog, Board.notes)]), [Board.notes], [])


def test_a_part_with_no_place_to_read_is_a_finding_and_never_a_pass() -> None:
    seen = [Seen("main", "Notes", box=(200, 0, 900, 600))]
    with pytest.raises(Mismatch, match="showed no place for menu"):
        InWindow().hold(cast(Any, None), Shows(Board.menu, Board.notes, layout=[LeftOf(Board.menu, Board.notes)]), [Board.menu, Board.notes], seen)
