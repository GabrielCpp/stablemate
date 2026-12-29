"""A book plays an app on a phone: it signs a person in through the phone's browser and hears what the app asks."""

from __future__ import annotations

import http.client
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ostler.book.framed import Head, Message
from ostler.book.labels import as_label
from ostler.book.nodes import Node
from ostler.book.screen import Component
from ostler.servicebook import Back, Drag, Interaction, Outside, Press, Pull, Upload, Viewport, pages as browsing, phones, signing
from ostler.servicebook.calls import Lost
from ostler.servicebook.judging import Account, Failed
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.naming import goes_by
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.photos import pick_photo
from ostler.servicebook.surfacing import surfaces
from ostler.servicebook.values import Asked, Mismatch
from servicebook_desk import alone
from test_book_phone_proxy import free_port

FILES = {
    "shared/__init__.py": "format = 1\n",
    "app/service.py": (
        "from ostler.servicebook import Actor, Entry, Service\n"
        "service = Service('app', format=1, about='Shows tickets.', app='app',\n"
        "                  entries=(Entry('phone', 'mobile', address='app'),))\n"
        "reader = Actor('reader')\n"
    ),
    "app/screens.py": (
        "from __future__ import annotations\n"
        "from ostler.servicebook import GoesTo, Interaction, Over, Part, Screen, Shows\n"
        "from .service import reader\n\n"
        "class PickAccount(Screen):\n"
        "    title = Part('heading', 'Pick an account.')\n"
        "    person = Part('button', '{name} ({email})')\n\n"
        "    def result(self) -> Shows:\n        return Shows(self.title, self.person)\n\n"
        "class Welcome(Screen):\n"
        "    enter = Part('button', 'Sign in')\n\n"
        "    def result(self) -> Shows:\n        return Shows(self.enter)\n\n"
        "class Enter(Interaction):\n"
        "    on = Welcome\n"
        "    touches = (Welcome.enter,)\n\n"
        "    def result(self) -> GoesTo:\n        return GoesTo(PickAccount)\n\n"
        "class Home(Screen):\n"
        "    by = reader\n"
        "    title = Part('heading', 'Hello')\n\n"
        "    def result(self) -> GoesTo | Shows:\n"
        "        if self.actor != reader:\n            return GoesTo(Welcome)\n"
        "        return Shows(self.title)\n\n"
        "class Pick(Interaction):\n"
        "    on = PickAccount\n"
        "    touches = (PickAccount.person,)\n\n"
        "    def result(self) -> GoesTo:\n        return GoesTo(Home)\n\n"
        "class List(Screen):\n"
        "    title = Part('heading', 'Tickets')\n"
        "    ticket = Part('button', 'Ticket {number}')\n\n"
        "    def result(self) -> Shows:\n        return Shows(self.title, self.ticket)\n\n"
        "class Settings(Screen):\n"
        "    alerts = Part('checkbox', 'Send alerts')\n\n"
        "    def result(self) -> Shows:\n        return Shows(self.alerts)\n\n"
        "class HomeWithNews(Screen):\n"
        "    by = reader\n"
        "    news = Part('button', 'News: {words}')\n\n"
        "    def result(self) -> GoesTo | Shows:\n"
        "        if self.actor != reader:\n            return GoesTo(Welcome)\n"
        "        return Shows(self.news, List.title, layout=[Over(self.news, List.title)])\n\n"
        "class TurnAlerts(Interaction):\n"
        "    on = Settings\n"
        "    touches = (Settings.alerts,)\n\n"
        "    def result(self) -> Shows:\n        return Shows(Settings.alerts)\n"
    ),
}
SCREENS = {
    "welcome": (("Sign in", "Button"),),
    "accounts": (("Pick an account.", "TextView"), ("Bob (bob@example.com)", "Button"), ("Ann (ann@example.com)", "Button")),
    "home": (("Hello", "View"),),
    "settings": (("Send alerts", "CheckBox"),),
}


class Handset:
    """A phone whose app asks for a sign-in until a person picks their account."""

    def __init__(self, app_id: str = "") -> None:
        self.at, self.held, self.done, self.serial = "welcome", "", [app_id], ""

    def nodes(self) -> list[Node]:
        return [Node("", (name,), kind, (0, 50 * at, 300, 50 * at + 40), True, name) for at, (name, kind) in enumerate(SCREENS[self.at])]

    def whole(self, heard: int) -> list[Node]:
        return self.nodes()

    def welcome_browser(self) -> None:
        self.done.append("welcome")

    def press(self, component: Component, within: Component | None = None) -> None:
        assert component.label is not None
        name = next(name for name, _ in SCREENS[self.at] if goes_by(str(component.label.same), name))
        if self.at == "welcome":
            self.at = "accounts"
        elif self.at == "accounts":
            self.at, self.held = "home", name

    def press_beside(self, component: Component) -> None:
        self.done.append(f"beside {component.label}")

    def back(self) -> None:
        self.done.append("back")

    def pull(self) -> None:
        self.done.append("pull")

    def restart(self) -> None:
        self.at = "home" if self.held else "welcome"

    def clear(self) -> None:
        self.at, self.held = "welcome", ""

    def start(self) -> None:
        self.done.append("start")

    def stop(self) -> None:
        self.done.append("stop")

    def adb(self, *args: str, **_: Any) -> str:
        self.done.append(" ".join(args) if args[0] == "shell" else args[0])
        return ""

    def leave(self) -> None:
        self.done.append("leave")

    def launch(self) -> None:
        self.done.append("launch")


class Api(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        kind = "text/html" if self.path == "/page" else "application/json"
        self.send_response(200)
        self.send_header("content-type", kind)
        self.send_header("content-length", "2")
        self.end_headers()
        self.wfile.write(b"[]")

    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture
def server() -> Iterator[str]:
    held = HTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=held.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{held.server_address[1]}"
    held.shutdown()
    held.server_close()


@pytest.fixture
def port() -> int:
    return free_port()


@pytest.fixture
def phone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, server: str, port: int) -> Iterator[Any]:
    for late in (signing, browsing):
        monkeypatch.setattr(late, "SHOWS_SECONDS", 0.2)
    monkeypatch.setattr(phones, "Phone", Handset)
    for name, body in FILES.items():
        path = tmp_path / "services/desk" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    (tmp_path / "app.apk").write_bytes(b"")
    with alone():
        library = Library(tmp_path)
        book = library.book("services.desk.app")
        reader = import_module("services.desk.app.service").reader
        account = Account(reader, None, told={"email": "ann@example.com"})
        told = {"app": "com.example.desk", "apk": str(tmp_path / "app.apk"), "listens": {port: "api"}}
        stack = SimpleNamespace(file="stack.yml", at=lambda _: server, addresses=lambda: {"api": server},
                                behind=lambda _: SimpleNamespace(name="app"), launch=lambda _: told)
        player: Any = SimpleNamespace(library=library, entries=SimpleNamespace(offline=False), past=lambda failed: failed.view, stack=stack,
                                      judge=SimpleNamespace(outcomes=Outcomes(library)), account=lambda _: account,
                                      asked=lambda _, who, sent: Asked(who, sent, {}))
        pages: Any = surfaces(player, book)
        yield SimpleNamespace(pages=pages, book=book.elements, reader=reader, account=account, told=told)
        pages.close()


def test_a_person_signs_in_through_the_screens_that_ask_who_they_are(phone: Any) -> None:
    window = phone.pages.window(phone.account)
    phone.pages.go(window, phone.book["Home"])
    assert signing.enter(phone.pages, window, phone.book["Home"], phone.account) == (phone.book["Welcome"],)
    assert window.page.held == "Ann (ann@example.com)"


def test_a_stranger_who_is_shown_the_home_screen_is_a_failure(phone: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    phone.pages.stranger(phone.book["Home"])
    monkeypatch.setattr(Handset, "restart", lambda self: setattr(self, "at", "home"))
    with pytest.raises(Failed) as stopped:
        phone.pages.stranger(phone.book["Home"])
    assert stopped.value.mismatch.book == "shows Welcome"


def test_the_next_person_finds_nothing_of_the_last_one(phone: Any) -> None:
    window = phone.pages.window(phone.account)
    window.page.held = "Ann (ann@example.com)"
    assert phone.pages.window(phone.account).page.held
    assert not phone.pages.window(None).page.held


def test_what_the_app_asks_is_heard_as_the_address_it_reached_sees_it(phone: Any, port: int, server: str) -> None:
    window = phone.pages.window(phone.account)
    for path, drawn in (("/v1/tickets?open=yes", {}), ("/page", {}), ("/favicon.ico", {}), ("/logo", {"Sec-Fetch-Dest": "image"})):
        line = http.client.HTTPConnection("127.0.0.1", port)
        line.request("GET", path, headers={"Authorization": "Bearer proof", **drawn})
        assert line.getresponse().read() == b"[]"
        line.close()
    phone.pages.proxies[0].stop()
    assert window.asked == [("GET", f"{server}/v1/tickets")]
    first = window.answers[0]
    assert (first.url, first.status, first.text()) == (f"{server}/v1/tickets?open=yes", 200, "[]")
    assert first.request.headers["authorization"] == "Bearer proof"
    assert first.headers["content-type"] == "application/json"


def test_a_request_the_address_never_answered_is_lost(phone: Any) -> None:
    window = phone.pages.window(phone.account)
    heard = phones.Overheard("http://api.test", phone.pages.hear)
    head = Head("GET /v1/tickets HTTP/1.1", [("Host", "api.test")])
    heard.lose(Message(head, b"", True))
    assert [type(each) for each in window.answers] == [Lost]
    assert window.answers[0].request.url == "http://api.test/v1/tickets"


def test_the_app_is_installed_once_and_put_away_at_the_end(phone: Any) -> None:
    page = phone.pages.window(phone.account).page
    phone.pages.window(phone.account)
    phone.pages.close()
    assert page.done == ["com.example.desk", "start", "welcome", "install", "reverse", "stop"]


def test_a_stack_that_names_no_package_file_says_so(phone: Any) -> None:
    phone.told["apk"] = "/nowhere/app.apk"
    with pytest.raises(BookError, match="which is no file"):
        phone.pages.window(phone.account)


def test_a_phone_plays_at_its_own_size(phone: Any) -> None:
    with pytest.raises(BookError, match="plays at its own size"):
        phone.pages.fit(phone.pages.window(phone.account), Viewport("narrow", 320, 640))


def test_a_box_is_tapped_but_takes_no_state_the_phone_cannot_tell(phone: Any) -> None:
    window = phone.pages.window(phone.account)
    window.page.at = "settings"
    of = phone.book["TurnAlerts"]

    phone.pages.touch(window, of, {})
    with pytest.raises(BookError, match="does not tell whether alerts is ticked"):
        phone.pages.touch(window, of, {"alerts": True})


def test_a_phone_tells_whether_a_box_is_ticked() -> None:
    boxes = [Node("", (name,), kind, (0, 0, 9, 9), True, name, checked=ticked)
             for name, kind, ticked in (("Push", "CheckBox", True), ("Text", "Switch", False), ("Read", "Button", False))]

    seen = phones.seen_of(boxes, [])
    assert [("checked" in each.states, "checked" in each.unread) for each in seen] == [(True, False), (False, False), (False, True)]


def test_a_key_is_pressed_on_a_phone_and_none_is_held_down(phone: Any) -> None:
    window = phone.pages.window(phone.account)
    window.page.at = "settings"
    settings = phone.book["Settings"]

    def pressing(key: str) -> Any:
        return type("Doing", (Interaction,), {"on": settings, "touches": (Press(key),)})

    phone.pages.touch(window, pressing("Enter"), {})
    phone.pages.touch(window, pressing("a"), {})
    assert window.page.done[-2:] == ["shell input keyevent 66", "shell input text a"]
    with pytest.raises(BookError, match="a phone's keyboard holds none"):
        phone.pages.touch(window, pressing("ctrl+a"), {})


def test_an_app_is_left_and_come_back_to_as_it_was(phone: Any) -> None:
    window = phone.pages.window(phone.account)
    window.page.at = "settings"

    phone.pages.leave(back=False)
    phone.pages.leave(back=True)

    assert window.page.done[-2:] == ["leave", "launch"]
    assert window.page.at == "settings"


def test_a_phone_taken_offline_loses_what_the_app_asks_until_it_is_back(phone: Any, port: int) -> None:
    window = phone.pages.window(phone.account)
    window.answers.clear()

    window.context.set_offline(True)
    with pytest.raises((http.client.HTTPException, OSError)):
        phone_asks(port, "/tickets")
    window.context.set_offline(False)
    assert phone_asks(port, "/tickets") == 200

    assert [type(each) for each in window.answers] == [Lost, phones.Answered]


def phone_asks(port: int, path: str) -> int:
    line = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    line.request("GET", path)
    answer = line.getresponse()
    answer.read()
    return answer.status


def test_a_photo_is_picked_as_the_newest_of_the_phone_and_a_text_file_is_refused() -> None:
    done: list[str] = []

    class Album:
        def adb(self, *args: str) -> str:
            done.append(Path(args[1]).name if args[0] == "push" else args[1])
            return ""

        def press(self, component: Component, within: Component | None = None) -> None:
            done.append(f"scrolls to {component.label.same if component.label else None}")

        def await_node(self, component: Component, present: bool) -> Component:
            return component

        def tap(self, found: Component) -> None:
            done.append(f"taps {found.label.same if found.label else None}")

    album: Any = Album()
    opens = Component(None, "button", as_label("Gallery"))
    pick_photo(album, opens, None, Upload("jam.png", b"png"))
    assert done == ["mkdir", "jam.png", "content", "scrolls to Gallery", "taps Photo taken on {when}"]
    with pytest.raises(BookError, match="no image"):
        pick_photo(album, opens, None, Upload("notes.txt", b"words"))


def test_a_phone_goes_back_and_is_tapped_beside_a_control_and_is_not_dragged(phone: Any) -> None:
    window = phone.pages.window(phone.account)
    window.page.at = "settings"
    alerts = phone.book["Settings"].alerts

    def step(*touches: Any) -> Any:
        return type("Doing", (Interaction,), {"on": phone.book["Settings"], "touches": touches})

    phone.pages.touch(window, step(Outside(alerts), Pull(), Back()), {})
    assert [each.split()[0] for each in window.page.done[-3:]] == ["beside", "pull", "back"]
    with pytest.raises(BookError, match="acts with Drag, and a phone"):
        phone.pages.touch(window, step(Drag(alerts, onto=alerts)), {})


def test_a_stack_started_again_elsewhere_still_hears_the_app(phone: Any, port: int, monkeypatch: pytest.MonkeyPatch) -> None:
    phone.pages.window(phone.account)
    first = [*phone.pages.proxies]
    phone.pages.window(phone.account)
    assert phone.pages.proxies == first
    monkeypatch.setattr(phone.pages.player.stack, "at", lambda _: "http://127.0.0.1:1")
    phone.pages.window(phone.account)
    assert [(each.port, each.target) for each in phone.pages.proxies] == [(port, ("127.0.0.1", 1))]


def test_a_banner_is_read_as_it_stands_with_the_page_under_it_around_it(phone: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    around = [Node("", ("Tickets",), "View", (10, 20, 200, 60), True, "Tickets"), Node("", ("Ticket 4",), "Button", (0, 100, 300, 140), True, "Ticket 4")]
    banner = Node("", ("News: it moved",), "Button", (0, 0, 280, 70), True, "News: it moved")
    monkeypatch.setattr(Handset, "nodes", lambda self: [banner, *around])
    monkeypatch.setattr(Handset, "whole", lambda self, heard: around)
    phone.pages.player.asked = lambda of, account, sends: Asked(account, sends, {})
    window = phone.pages.window(phone.account)
    assert phone.pages.judge(window, phone.book["HomeWithNews"], phone.account).seen.has("button", "News: it moved")
    assert len(phone.pages.snapshot(window)) == 3
    phone.pages.touch(window, type("Read", (Interaction,), {"on": phone.book["HomeWithNews"], "touches": ()}), {})
    assert len(phone.pages.snapshot(window)) == 2
    around.append(Node("", ("Buy now",), "Button", (0, 200, 300, 240), True, "Buy now"))
    with pytest.raises(Mismatch, match='names no button "Buy now"'):
        phone.pages.judge(window, phone.book["HomeWithNews"], phone.account)
