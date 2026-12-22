"""What a person pastes into a page and what a page copies for them, in a real browser and on a desktop session's clipboard."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from ostler.book.desktop import Desktop
from ostler.book.desktopsession import session_of
from ostler.book.desktopsession.linux import LinuxSession
from ostler.book.errors import BookError as DesktopError
from ostler.servicebook import Interaction, Part, Paste, Press, Screen, Shows
from ostler.servicebook.acting import act
from ostler.servicebook.browsing import Open
from ostler.servicebook.case_parts import Row
from ostler.servicebook.clipboard import OfPage
from ostler.servicebook.loading import BookError
from ostler.servicebook.seen import touched
from ostler.servicebook.values import Mismatch

PAGE = """<!doctype html><title>Desk</title><main>
<label>Find <input id="find" value="old "></label><div role="textbox" aria-label="Body" contenteditable="true"></div>
<button id="copy">Copy link</button><button>Do nothing</button></main><script>
document.getElementById("copy").onclick = () => navigator.clipboard.writeText("https://acme.test/ACME-2")
const find = document.getElementById("find")
find.onfocus = () => find.setSelectionRange(9, 9)
</script>"""


class Desk(Screen):
    """A desk of notes."""

    path = "/"
    find = Part("textbox", "Find")
    body = Part("textbox", "Body")
    copy = Part("button", "Copy link")
    idle = Part("button", "Do nothing")


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        opened = driver.chromium.launch()
        yield opened
        opened.close()


def opened(browser: Any, address: str) -> Open:
    context = browser.new_context()
    context.route("**/*", lambda route: route.fulfill(body=PAGE, content_type="text/html"))
    page = context.new_page()
    page.goto(address)
    return Open(context, page)


@pytest.fixture
def window(browser: Any) -> Iterator[Open]:
    window = opened(browser, "http://localhost/")
    yield window
    window.context.close()


def doing(*touches: Part | Press | Paste) -> type[Interaction]:
    return type("Doing", (Interaction,), {"on": Desk, "touches": touches})


def copying(copied: str) -> tuple[Shows, list[Row]]:
    case = Shows(Desk.copy, copied=copied)
    return case, [cast(Row, SimpleNamespace(out=(case,)))]


def test_a_paste_lands_beside_what_the_field_holds(window: Open) -> None:
    act(window.page, doing(Paste(Desk.find)), None, {"find": "two\twords"})
    assert window.page.get_by_role("textbox", name="Find").input_value() == "old two\twords"


def test_a_paste_as_html_keeps_its_marks(window: Open) -> None:
    act(window.page, doing(Paste(Desk.body, html=True)), None, {"body": "<b>Bold</b> rest"})
    body = window.page.get_by_role("textbox", name="Body")
    assert body.inner_text() == "Bold rest"
    assert body.locator("b").count() == 1


def test_a_pasted_part_counts_as_touched() -> None:
    assert touched(doing(Paste(Desk.find), Press("Enter"), Desk.copy)) == (Desk.find, Desk.copy)


@pytest.mark.parametrize("copied", ["https://acme.test/ACME-2", "https://acme.test/{key}", "https://acme.test/{other}"])
def test_what_an_action_copies_is_read(window: Open, copied: str) -> None:
    board = OfPage()
    case, rows = copying(copied)
    board.ready(window, rows, {"key": "ACME-2"})
    act(window.page, doing(Desk.copy), None, {})
    window.page.wait_for_function("() => navigator.clipboard.readText()")
    board.hold(window, case, {})


def test_a_copy_of_another_record_is_told(window: Open) -> None:
    board = OfPage()
    case, rows = copying("https://acme.test/{key}")
    board.ready(window, rows, {"key": "ACME-1"})
    act(window.page, doing(Desk.copy), None, {})
    window.page.wait_for_function("() => navigator.clipboard.readText()")
    with pytest.raises(Mismatch) as told:
        board.hold(window, case, {})
    assert "ACME-1" in str(told.value) and "ACME-2" in str(told.value)


def test_a_value_copied_before_the_action_never_passes(window: Open) -> None:
    board = OfPage()
    case, rows = copying("https://acme.test/ACME-2")
    board.write(window, "https://acme.test/ACME-2")
    board.ready(window, rows, {})
    act(window.page, doing(Desk.idle), None, {})
    with pytest.raises(Mismatch, match="empty"):
        board.hold(window, case, {})


def test_an_action_that_copies_nothing_leaves_the_clipboard(window: Open) -> None:
    board = OfPage()
    board.write(window, "kept")
    board.ready(window, [cast(Row, SimpleNamespace(out=(Shows(Desk.copy),)))], {})
    assert board.read(window) == "kept"


def test_a_screen_that_opens_cannot_claim_a_copy(window: Open) -> None:
    with pytest.raises(BookError, match="outside an action"):
        OfPage().hold(window, copying("x")[0], {})


def test_a_page_with_no_clipboard_says_why(browser: Any) -> None:
    window = opened(browser, "http://desk.test/")
    with pytest.raises(BookError, match="https page or to localhost"):
        OfPage().read(window)
    window.context.close()


def until_true(holds: Any, failed: str) -> Any:
    return next(got for got in iter(holds, None) if got)


def session(tmp_path: Path) -> Any:
    return session_of()(tmp_path, lambda name: (tmp_path / name).open("ab"), until_true)


def test_a_desktop_paste_fills_the_session_clipboard_then_the_field(monkeypatch: pytest.MonkeyPatch) -> None:
    said: list[Any] = []
    window = Desktop(("app",))
    monkeypatch.setattr(window, "opened_session", lambda: SimpleNamespace(copy=lambda text: said.append(("copy", text))))
    monkeypatch.setattr(window, "focus_on", lambda component: said.append(("focus", component)))
    monkeypatch.setattr(window, "ask", lambda op, **fields: said.append((op, fields["combo"].split("+")[-1])))
    window.paste(cast(Any, "field"), "two lines")
    assert said == [("copy", "two lines"), ("focus", "field"), ("keys", "v")]


def test_a_session_without_its_clipboard_tool_names_it(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(shutil, "which", lambda tool: None)
    with pytest.raises(DesktopError, match="needs"):
        session(tmp_path).copied()


def test_a_copy_ends_once_the_clipboard_gives_the_text_back(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    held = iter(["", "", "two lines"])
    waited: list[bool] = []

    def until(holds: Any, failed: str) -> None:
        while not waited or not waited[-1]:
            waited.append(holds())

    here = LinuxSession(tmp_path, lambda name: (tmp_path / name).open("ab"), until)
    monkeypatch.setattr(here, "clipboard", lambda command, **given: SimpleNamespace(
        stdout=next(held) if command == here.pastes else None))
    here.copy("two lines")
    assert waited == [False, False, True]


def test_a_session_keeps_what_is_copied(tmp_path: Path) -> None:
    here = session(tmp_path)
    if here.missing() or shutil.which(here.copies[0]) is None:
        pytest.skip("this machine has no desktop session or no clipboard tool")
    try:
        here.open()
        here.copy("été\nline")
        assert here.copied() == "été\nline"
    finally:
        here.close()
