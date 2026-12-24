"""What a person meets around a page: the title of its tab or window, and the web address an action opens."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from ostler.book.desktop import Desktop
from ostler.book.desktopsession.linux import LinuxSession
from ostler.book.errors import BookError as DesktopError
from ostler.servicebook import Part, Screen, Shows
from ostler.servicebook.around import AroundApp, AroundPage, AroundPhone
from ostler.servicebook.browsing import Open, open_in
from ostler.servicebook.case_parts import Row
from ostler.servicebook.loading import BookError
from ostler.servicebook.values import Mismatch

HOME = "http://localhost/"
SITE = "https://acme.test"
PAGE = """<!doctype html><title>(2) Desk</title><main><button>Do nothing</button>
<button onclick="window.open('https://acme.test/ACME-2')">Open</button>
<a href="https://acme.test/ACME-2" target="_blank" rel="noopener">Follow</a>
<button onclick="const tab = window.open(''); tab.location = 'https://acme.test/ACME-2'">Open late</button>
<button onclick="window.open('https://acme.test')">Open the site</button></main>"""


class Desk(Screen):
    """A desk of notes."""

    path = "/"
    window_title = "({count}) Desk"
    idle = Part("button", "Do nothing")


class Untitled(Screen):
    """A screen whose title the book leaves out."""

    path = "/"
    idle = Part("button", "Do nothing")


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        opened = driver.chromium.launch()
        yield opened
        opened.close()


@pytest.fixture
def window(browser: Any) -> Iterator[Open]:
    window = open_in(browser, [])
    window.context.route("**/*", lambda route: route.fulfill(body=PAGE, content_type="text/html"))
    window.page.goto(HOME)
    yield window
    window.context.close()


def opening(address: str | None) -> tuple[Shows, list[Row]]:
    case = Shows(Untitled.idle, opens=address)
    return case, [cast(Row, SimpleNamespace(out=(case,)))]


def pressed(window: Open, role: Any, name: str) -> None:
    window.page.get_by_role(role, name=name, exact=True).click()


def settled(around: AroundPage, window: Open, case: Shows) -> None:
    for _ in range(100):
        try:
            return around.hold(window, Untitled, case, {})
        except Mismatch:
            window.page.evaluate("() => new Promise(requestAnimationFrame)")
    around.hold(window, Untitled, case, {})


@pytest.mark.parametrize("raw", [{"count": 2}, {}])
def test_a_tab_title_is_read_with_its_blanks(window: Open, raw: dict[str, Any]) -> None:
    AroundPage().hold(window, Desk, Shows(Desk.idle), raw)


def test_a_tab_title_that_differs_is_told(window: Open) -> None:
    with pytest.raises(Mismatch) as told:
        AroundPage().hold(window, Desk, Shows(Desk.idle), {"count": 3})
    assert "(3) Desk" in str(told.value) and "(2) Desk" in str(told.value)


def test_a_case_states_its_own_title(window: Open) -> None:
    with pytest.raises(Mismatch, match="Saved"):
        AroundPage().hold(window, Desk, Shows(Desk.idle, window_title="Saved"), {"count": 2})


def test_a_screen_that_states_no_title_is_not_held_to_one(window: Open) -> None:
    AroundPage().hold(window, Untitled, Shows(Untitled.idle), {})


@pytest.mark.parametrize(("role", "name"), [("button", "Open"), ("link", "Follow"), ("button", "Open late")])
@pytest.mark.parametrize("address", ["https://acme.test/ACME-2", "https://acme.test/{key}", "https://acme.test/{other}"])
def test_an_address_opened_in_another_tab_is_read_and_the_page_stays(window: Open, role: str, name: str, address: str) -> None:
    around, (case, rows) = AroundPage(), opening(address)
    around.ready(window, rows, {"key": "ACME-2"})
    pressed(window, role, name)
    settled(around, window, case)
    assert window.page.url == HOME


@pytest.mark.parametrize("kind", ["text/html", "application/zip"])
@pytest.mark.parametrize(("role", "name"), [("button", "Open"), ("link", "Follow"), ("button", "Open late")])
def test_a_tab_that_arrives_after_the_next_act_began_is_never_turned_to(window: Open, role: str, name: str, kind: str) -> None:
    window.context.route(f"{SITE}/**", lambda route: route.fulfill(body=PAGE, content_type=kind))
    around, (case, rows), home = AroundPage(), opening(f"{SITE}/ACME-2"), window.page
    around.ready(window, rows, {})
    pressed(window, role, name)
    settled(around, window, case)
    around.ready(window, [], {})
    for _ in range(20):
        home.evaluate("() => new Promise(requestAnimationFrame)")
    assert window.page is home and window.context.pages == [home]
    window.context.unroute(f"{SITE}/**")
    with window.context.expect_page():
        pressed(window, "button", "Open")
    assert window.page is not home


def test_a_site_opened_without_a_path_is_the_site(window: Open) -> None:
    around, (case, rows) = AroundPage(), opening("https://acme.test")
    around.ready(window, rows, {})
    pressed(window, "button", "Open the site")
    settled(around, window, case)


def test_an_address_of_another_record_is_told(window: Open) -> None:
    around, (case, rows) = AroundPage(), opening("https://acme.test/{key}")
    around.ready(window, rows, {"key": "ACME-1"})
    pressed(window, "button", "Open")
    with pytest.raises(Mismatch) as told:
        settled(around, window, case)
    assert "ACME-1" in str(told.value) and "ACME-2" in str(told.value)


def test_an_address_opened_before_the_action_never_passes(window: Open) -> None:
    around, (case, rows) = AroundPage(), opening("https://acme.test/ACME-2")
    around.ready(window, rows, {})
    pressed(window, "button", "Open")
    settled(around, window, case)
    around.ready(window, rows, {})
    pressed(window, "button", "Do nothing")
    with pytest.raises(Mismatch, match="opened no address"):
        settled(around, window, case)


def test_a_tab_no_case_calls_an_address_is_still_turned_to(window: Open) -> None:
    around, (_, rows) = AroundPage(), opening(None)
    around.ready(window, rows, {})
    with window.context.expect_page():
        pressed(window, "button", "Open")
    assert window.page.url == "https://acme.test/ACME-2"


def test_a_screen_that_opens_cannot_claim_an_address(window: Open) -> None:
    with pytest.raises(BookError, match="outside an action"):
        AroundPage().hold(window, Untitled, opening("https://acme.test")[0], {})


def test_a_screen_read_whole_is_held_to_its_title(window: Open) -> None:
    of = type("Renamed", (Untitled,), {"window_title": "Desk"})
    around = AroundPage()
    around.sent = {"count": 2}
    with pytest.raises(Mismatch, match="is titled|was titled"):
        around.titled(window, of.window_title, {})
    around.titled(window, "({count}) Desk", {"count": 2})


@pytest.mark.parametrize("claim", [{"window_title": "Desk"}, {"opens": "https://acme.test"}, {"copied": "x"}])
def test_a_phone_says_it_has_none_of_these(claim: dict[str, Any]) -> None:
    case = Shows(Untitled.idle, **claim)
    around = AroundPhone()
    with pytest.raises(BookError, match="phone"):
        around.ready(cast(Any, None), [cast(Row, SimpleNamespace(out=(case,)))], {})
        around.hold(cast(Any, None), Untitled, case, {})


def test_a_desktop_window_gives_its_title(monkeypatch: pytest.MonkeyPatch) -> None:
    desktop = Desktop(("app",))
    monkeypatch.setattr(desktop, "ask", lambda op, **_: {"title": "(2) Desk"} if op == "title" else {})
    AroundApp().hold(cast(Any, SimpleNamespace(page=desktop)), Desk, Shows(Desk.idle), {"count": 2})


def until_true(holds: Any, failed: str) -> Any:
    return next(got for got in iter(holds, None) if got)


def test_a_linux_session_keeps_each_address_its_app_opens(tmp_path: Path) -> None:
    here = LinuxSession(tmp_path, lambda name: (tmp_path / name).open("ab"), until_true)
    if here.missing():
        pytest.skip("this machine has no desktop session")
    try:
        here.open()
        for address in ("https://acme.test/ACME-1", "https://acme.test/a b"):
            subprocess.run(["xdg-open", address], env={**here.env, "HOME": "/nowhere"}, check=True)
        assert here.opened() == ["https://acme.test/ACME-1", "https://acme.test/a b"]
        here.forget_opened()
        assert here.opened() == []
    finally:
        here.close()


def test_a_session_that_cannot_watch_its_addresses_says_so(tmp_path: Path) -> None:
    from ostler.book.desktopsession.mac import MacSession

    with pytest.raises(DesktopError, match="cannot tell"):
        MacSession(tmp_path, lambda name: (tmp_path / name).open("ab"), until_true).opened()
