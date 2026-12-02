"""A web press acts only on a target that is on screen and uncovered."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

import pytest

from ostler.book import Browser, BookError, Screen, T
from ostler.book.screen import Button


class Page(Screen):
    go = Button(None, T(en="Go", fr="Aller"))


@contextmanager
def served(body: str) -> Iterator[Browser]:
    html = ("<!doctype html><html><body style='margin:0'>" + body + "</body></html>")

    def answer(route: Any) -> None:
        route.fulfill(content_type="text/html", body=html)

    found = Browser("http://screen.test", "en", lang_query=None)
    found.start()
    found.context.route("**/*", answer)
    try:
        found.open("/")
        yield found
    finally:
        found.stop()


CLICKED = "onclick=\"document.body.dataset.clicked='yes'\""


def test_a_button_under_a_fixed_overlay_fails_and_names_the_overlay() -> None:
    body = (f"<button {CLICKED}>Go</button>"
            "<div id='cookies' style='position:fixed;top:0;left:0;width:100%;height:100%'>We use cookies</div>")
    with served(body) as browser:
        with pytest.raises(BookError, match=r"Go.*covered by.*cookies"):
            browser.press(Page.go)
        assert browser.page.evaluate("document.body.dataset.clicked") is None


def test_a_button_below_the_fold_is_scrolled_to_and_pressed() -> None:
    with served(f"<div style='height:5000px'></div><button {CLICKED}>Go</button>") as browser:
        assert browser.page.evaluate("window.scrollY") == 0
        browser.press(Page.go)
        assert browser.page.evaluate("window.scrollY") > 0
        assert browser.page.evaluate("document.body.dataset.clicked") == "yes"


def test_a_button_of_no_size_fails_and_says_so() -> None:
    body = f"<button {CLICKED} style='width:0;height:0;padding:0;border:0;overflow:hidden'>Go</button>"
    with served(body) as browser:
        with pytest.raises(BookError, match=r"Go.*zero size"):
            browser.press(Page.go)
