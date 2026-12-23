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
from ostler.servicebook.scrolling import Phone, moved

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


@pytest.mark.parametrize("rows", [ROWS, ROWS[:3]])
def test_a_list_is_pulled_from_its_top_whether_or_not_it_fills_the_screen(monkeypatch: pytest.MonkeyPatch, rows: list[str]) -> None:
    phone, pulled = Screen(rows), []
    adb = Screen.adb

    def pulling(self: Screen, *args: str, timeout: float = 120) -> str:
        if args[1:3] == ("input", "swipe"):
            pulled.append((self.at, int(args[4]), int(args[6])))
        return adb(self, *args, timeout=timeout)

    phone.locate(Component(None, "button", as_label(rows[-1])))
    monkeypatch.setattr(Screen, "adb", pulling)
    phone.pull()
    at, start, end = pulled[-1]
    assert at <= 7
    assert TOP < start < end < BOTTOM
    assert end - start >= (BOTTOM - TOP) // 2


def test_a_screen_the_keyboard_moved_is_read_from_its_top() -> None:
    phone = Screen(ROWS)
    phone.whole(0)
    phone.at = 160
    assert named(phone.whole(1)) == ["Home", *ROWS]
    assert phone.at <= 7


def test_a_screen_whose_content_changed_at_its_top_is_not_pulled() -> None:
    phone = Screen(["Heading", "Card", *ROWS])
    phone.whole(0)
    phone.rows, before = ["Heading", *ROWS], phone.swipes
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


class Typed(Screen):
    """A phone whose keyboard opened over the app."""

    typing = True

    def nodes(self) -> list[Node]:
        keys = [Node("", ("q",), "Button", (0, 0, 9, 9), True, "")]
        return keys if self.typing else super().nodes()

    def adb(self, *args: str, timeout: float = 120) -> str:
        if args == ("shell", "input", "keyevent", "4"):
            self.typing = False
        return "mInputShown=true" if self.typing and "input_method" in args else super().adb(*args, timeout=timeout)


def test_the_keyboard_is_put_away_before_the_screen_is_read() -> None:
    assert named(Typed(ROWS[:3]).whole(0)) == [*ROWS[:3], "Home"]


def test_the_keyboard_is_put_away_before_a_control_is_looked_for() -> None:
    assert Typed(ROWS[:3]).locate(Component(None, "button", as_label("Report"))).names == ("Report",)


def test_cards_redrawn_a_pixel_taller_still_say_how_far_a_swipe_went() -> None:
    def drawn(tops: list[tuple[int, int]]) -> list[Node]:
        cards = [Node("", (f"Card {place}",), "Button", (0, top, 300, bottom), True, "") for place, (top, bottom) in enumerate(tops)]
        return [*cards, Node("", ("New card",), "Button", (200, 450, 300, 490), True, "")]

    before = drawn([(100, 200), (210, 311), (321, 421)])
    assert moved(before, drawn([(-5, 96), (106, 206), (216, 317)]), 200) in (104, 105)


class Slow(Screen):
    """A phone that keeps the first of each swipe, and takes a swipe no longer than that for a tap."""

    def __init__(self, rows: list[str]) -> None:
        super().__init__(rows)
        self.tapped = 0

    def adb(self, *args: str, timeout: float = 120) -> str:
        if args[1:3] == ("input", "swipe"):
            went = int(args[4]) - int(args[6])
            self.tapped += abs(went) <= 21
            self.at = max(0, min(TALL * len(self.rows) - (BOTTOM - TOP), self.at + went - (21 if went > 0 else -21)))
        return ""


def test_the_way_back_to_the_top_never_ends_on_a_swipe_so_short_it_is_a_tap() -> None:
    phone = Slow(ROWS)
    assert named(phone.whole(0)) == ["Home", *ROWS]
    assert phone.tapped == 0
    assert phone.at <= 32


class Labelled(Screen):
    """A phone whose rows are a label each, with a box of the same name under every one."""

    def nodes(self) -> list[Node]:
        return [replace(node, kind="CheckBox" if node.names == ("Text",) else "View") for node in super().nodes()]


def test_a_control_under_a_label_is_found_by_that_label_wherever_it_lies() -> None:
    phone = Labelled(["Ticket assigned", "Text", "New comments", "Text", "Mentions", "Text", "Reports", "The end"])
    text = Component(None, "checkbox", as_label("Text"))

    def under(name: str) -> Component:
        return Component(None, "text", as_label(name))

    assert phone.locate(text, under("New comments")).box[1] == TOP + 3 * TALL
    phone.locate(text, under("Mentions"))
    above = max((node for node in phone.nodes() if node.kind == "View" and node.names and node.names != ("Home",)
                 and node.box[1] < phone.locate(text, under("Mentions")).box[1]), key=lambda node: node.box[1])
    assert above.names == ("Mentions",)
    assert phone.held_by(phone.nodes(), text, under("Reports")) is None


class Warned(Screen):
    """A phone whose app shows a message at the very bottom, which can be dragged away. A drag up from the edge goes home."""

    home = False

    def nodes(self) -> list[Node]:
        if self.home:
            return [Node("", ("Google Lens",), "Button", (0, 0, 300, 600), True, "")]
        return [Node("", ("Ticket",), "View", (0, 0, 300, 50), True, ""),
                Node("", ("Something went wrong",), "View", (0, 530, 300, 600), True, "", scrolls=True)]

    def adb(self, *args: str, timeout: float = 120) -> str:
        if args[1:3] == ("input", "swipe"):
            self.home = self.home or int(args[4]) > 580
        return ""


def test_a_message_at_the_bottom_edge_is_read_without_leaving_the_app() -> None:
    phone = Warned([])
    assert [name for node in phone.whole(0) for name in node.names] == ["Ticket", "Something went wrong"]
    assert not phone.home


class Sticky(Screen):
    """A phone that moves nothing until a finger went 21 pixels."""

    def adb(self, *args: str, timeout: float = 120) -> str:
        if args[1:3] == ("input", "swipe"):
            self.swipes += 1
            by = int(args[4]) - int(args[6])
            went = max(0, abs(by) - 21) * (1 if by > 0 else -1)
            self.at = max(0, min(TALL * len(self.rows) - (BOTTOM - TOP), self.at + went))
        return ""


def test_a_screen_read_again_and_again_stays_at_its_top() -> None:
    phone = Sticky(ROWS)
    for heard in range(4):
        assert named(phone.whole(heard))[1] == "Hello"
        assert phone.at == 0
