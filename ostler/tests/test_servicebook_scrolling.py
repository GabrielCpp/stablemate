"""A play reads and reaches the part of a phone's screen that lies past its edge."""

from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest

from ostler.book.labels import as_label
from ostler.book.nodes import Node, nodes_of
from ostler.book.screen import Component
from ostler.servicebook.scrolling import Phone

ROWS = ["Hello", "Report", "Pixel 9", "Report", "ThinkBook 14", "Report", "Seat", "Report", "The end"]
TALL, TOP, BOTTOM = 100, 100, 500


class Screen(Phone):
    """A phone whose list is taller than its screen, with a tab bar that stays."""

    def __init__(self, rows: list[str]) -> None:
        super().__init__("com.example.desk")
        self.rows, self.at, self.swipes, self.timeout = rows, 0, 0, 0.1

    def nodes(self) -> list[Node]:
        out = [Node("", (f"12:{self.swipes:02}",), "TextView", (0, 0, 90, 20), True, "")]
        if TALL * len(self.rows) > BOTTOM - TOP:
            out.append(Node("", (), "View", (0, TOP, 300, BOTTOM), True, "", scrolls=True))
        for place, name in enumerate(self.rows):
            top, bottom = max(TOP, TOP + place * TALL - self.at), min(BOTTOM, TOP + (place + 1) * TALL - self.at)
            if bottom > top:
                out.append(Node("", (name,), "Button", (0, top, 300, bottom), True, ""))
        return [*out, Node("", ("Home",), "Button", (0, BOTTOM, 300, BOTTOM + 50), True, "")]

    def adb(self, *args: str, timeout: float = 120) -> str:
        if args[1:3] == ("input", "swipe"):
            self.swipes += 1
            most = TALL * len(self.rows) - (BOTTOM - TOP)
            self.at = max(0, min(most, self.at + int(args[4]) - int(args[6]) - 7))
        return ""


def named(nodes: list[Node]) -> list[str]:
    return [node.names[0] for node in nodes if node.kind == "Button"]


def test_a_reading_holds_what_a_person_scrolls_to_and_leaves_the_screen_where_it_was() -> None:
    phone = Screen(ROWS)
    assert named(phone.whole(0)) == ["Home", *ROWS]
    assert phone.at <= 7


def test_a_screen_is_scrolled_again_only_once_the_app_heard_something() -> None:
    phone = Screen(ROWS)
    phone.whole(0)
    scrolled = phone.swipes
    assert named(phone.whole(0)) == ["Home", *ROWS]
    assert phone.swipes == scrolled
    phone.rows = [*ROWS[:-1], "A later end"]
    assert named(phone.whole(1))[-1] == "A later end"


def test_a_screen_that_fits_is_never_scrolled() -> None:
    phone = Screen(ROWS[:3])
    assert named(phone.whole(0)) == [*ROWS[:3], "Home"]
    assert phone.swipes == 0


def test_a_control_past_the_edge_is_scrolled_to() -> None:
    phone = Screen(ROWS)
    found = phone.locate(Component(None, "button", as_label("The end")))
    assert found in phone.nodes()


def test_a_button_every_card_repeats_is_found_in_the_card_named(monkeypatch: pytest.MonkeyPatch) -> None:
    phone, read = Screen(ROWS), Screen.nodes

    def cards(self: Screen) -> list[Node]:
        screen = read(self)
        return [*screen, *(replace(each, names=(f"Card of {each.names[0]}",), box=(*each.box[:3], each.box[3] + TALL)) for each in screen if each.kind == "Button")]

    monkeypatch.setattr(Screen, "nodes", cards)
    found = phone.locate(Component(None, "button", as_label("Report")), Component(None, "button", as_label("Card of ThinkBook 14")))
    title = next(node for node in read(phone) if node.names == ("ThinkBook 14",))
    assert found.box[1] == title.box[3]


def test_a_screen_opened_since_is_not_pulled_at_its_top() -> None:
    phone = Screen(ROWS)
    phone.locate(Component(None, "button", as_label("The end")))
    phone.rows, phone.at, before = [f"Article {place}" for place in range(9)], 0, phone.swipes
    phone.top()
    assert phone.swipes == before


def test_the_hierarchy_says_what_scrolls() -> None:
    raw = '{"attributes": {"bounds": "[0,0][9,9]", "scrollable": "true"}, "children": [{"attributes": {"bounds": "[0,0][3,3]"}}]}'
    assert [node.scrolls for node in nodes_of(raw)] == [True, False]


@pytest.mark.parametrize(("emulated", "cleared"), [("1", ["com.example.desk", "com.android.chrome"]), ("", ["com.example.desk"])])
def test_only_an_emulators_browser_is_cleared(monkeypatch: pytest.MonkeyPatch, emulated: str, cleared: list[str]) -> None:
    phone, asked = Phone("com.example.desk"), list[tuple[str, ...]]()

    def adb(*args: str, **_: Any) -> str:
        asked.append(args)
        return emulated

    monkeypatch.setattr(phone, "adb", adb)
    phone.clear()
    assert [args[-1] for args in asked if "clear" in args] == cleared


def drawn(name: str, box: str, kind: str = "android.view.View", id: str = "") -> dict[str, Any]:
    return {"attributes": {"text": name, "bounds": box, "class": kind, "resource-id": id}}


CLOCK = [drawn("", "[0,0][1080,128]", id="com.android.systemui:id/status_bar"), drawn("12:27", "[50,43][175,86]"),
         drawn("Battery full", "[985,47][1005,81]", id="com.android.systemui:id/battery")]
BROWSER_BAR = [drawn("Share", "[828,128][954,275]", "android.widget.ImageButton", "com.android.chrome:id/share")]


@pytest.mark.parametrize(("screen", "names"), [
    ([drawn("Hello", "[0,200][1080,300]")], ["Hello"]),
    ([*BROWSER_BAR, drawn("Sign in", "[0,275][1080,2339]", "android.webkit.WebView"), drawn("•", "[38,401][46,424]"), drawn("Ann", "[53,401][400,426]")], ["Ann"]),
    ([drawn("Terms", "[0,275][1080,2339]", "android.webkit.WebView"), drawn("Accept", "[0,140][1080,200]")], ["Terms", "Accept"]),
])
def test_a_screen_is_what_the_app_shows_and_not_the_phones_own_bars(monkeypatch: pytest.MonkeyPatch, screen: list[dict[str, Any]], names: list[str]) -> None:
    phone = Phone("com.example.desk")
    monkeypatch.setattr(phone, "_screen", SimpleNamespace(resident_reader=lambda _: json.dumps({"children": [*screen, *CLOCK]})))
    assert [name for node in phone.nodes() for name in node.names] == names
