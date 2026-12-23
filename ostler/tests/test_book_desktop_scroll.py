"""A press on a row a desktop app told of and did not draw."""

from __future__ import annotations

from typing import Any

import pytest

from ostler.book import BookError, Desktop, T
from ostler.book.screen import Button
from test_book_desktop import raw

ROWS, FITS, HIGH, PER_NOTCH = 250, 15, 30, 2


class LongList:
    """An app that draws the rows that fit and tells a screen reader of the rest with no box and no action."""

    def __init__(self, first: int = 0, *, stuck: bool = False) -> None:
        self.first = first
        self.stuck = stuck
        self.pressed: list[str] = []
        self.at: list[tuple[int, int]] = []

    def row(self, at: int) -> dict[str, Any]:
        if self.first <= at < self.first + FITS:
            top = 100 + (at - self.first) * HIGH
            return raw([0, 1, at], "push button", (50, top, 450, top + HIGH), name=f"Row {at}", actions=("click",))
        return raw([0, 1, at], "push button", (0, 0, 0, 0), name=f"Row {at}")

    def ask(self, op: str, **fields: Any) -> dict[str, Any]:
        if op == "tree":
            return {"nodes": [raw([0], "frame", (0, 0, 800, 600)), raw([0, 0], "push button", (0, 0, 80, 30), name="Menu"),
                              *(self.row(at) for at in range(ROWS))]}
        if op == "window":
            return {"window": [0, 0, 800, 600]}
        if op == "wheel":
            self.at.append((fields["x"], fields["y"]))
            if not self.stuck:
                self.first = min(max(0, self.first + fields["notches"] * PER_NOTCH), ROWS - FITS)
        if op == "act":
            self.pressed.append(self.row(fields["path"][-1])["name"])
        return {"acted": True}


def desktop(monkeypatch: pytest.MonkeyPatch, app: LongList, *, timeout: float = 30.0) -> Desktop:
    monkeypatch.setattr(Desktop, "ask", lambda _self, op, **fields: app.ask(op, **fields))
    return Desktop(("/bin/true",), lang="en", timeout=timeout)


@pytest.mark.parametrize(("first", "wanted"), [(0, 249), (0, 130), (235, 0), (235, 97)])
def test_a_row_past_either_edge_is_scrolled_to_and_pressed(monkeypatch: pytest.MonkeyPatch, first: int, wanted: int) -> None:
    app = LongList(first)

    desktop(monkeypatch, app).press(Button(None, T(en=f"Row {wanted}")))

    assert app.pressed == [f"Row {wanted}"]
    assert app.first <= wanted < app.first + FITS
    assert set(app.at) == {(250, 325)}


def test_a_row_in_view_is_pressed_with_no_scroll(monkeypatch: pytest.MonkeyPatch) -> None:
    app = LongList()

    desktop(monkeypatch, app).press(Button(None, T(en="Row 3")))

    assert (app.pressed, app.at) == (["Row 3"], [])


def test_a_row_no_scroll_brings_into_view_fails_naming_it(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(BookError, match="Row 200.* stayed out of view"):
        desktop(monkeypatch, LongList(stuck=True), timeout=0.0).press(Button(None, T(en="Row 200")))
