"""A web press acts only on a target that is on screen and uncovered."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

import pytest

from ostler.book import Browser, BookError, Screen, T
from ostler.book.screen import Button, Field, Text


class Page(Screen):
    go = Button(None, T(en="Go", fr="Aller"))
    tab = Text(None, "Discover")
    person = Field(None, "Name")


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


def test_a_text_under_a_layer_of_its_own_control_is_pressed() -> None:
    body = (f"<button role='tab' {CLICKED} style='position:relative;width:200px;height:48px'>"
            "<span>Discover</span>"
            "<span style='position:absolute;top:0;left:0;width:100%;height:100%'></span></button>")
    with served(body) as browser:
        browser.press(Page.tab)
        assert browser.page.evaluate("document.body.dataset.clicked") == "yes"


def test_a_field_under_its_own_floating_label_is_filled() -> None:
    body = ("<div style='position:relative;width:300px;height:56px'>"
            "<input id='name' style='width:100%;height:100%'>"
            "<label for='name' style='position:absolute;top:0;left:0;width:100%;height:100%'>Name</label></div>")
    with served(body) as browser:
        browser.fill(Page.person, "Ava")
        assert browser.page.evaluate("document.getElementById('name').value") == "Ava"


def test_a_layer_inside_another_control_still_covers() -> None:
    body = (f"<div style='position:relative;width:200px;height:48px'><button {CLICKED} style='width:100%;height:100%'>Go</button>"
            "<button id='other' style='position:absolute;top:0;left:0;width:100%;height:100%'><span></span></button></div>")
    with served(body) as browser:
        with pytest.raises(BookError, match=r"Go.*covered by.*other"):
            browser.press(Page.go)


def test_a_cover_that_slides_away_is_waited_out() -> None:
    body = (f"<button {CLICKED}>Go</button>"
            "<div id='drawer' style='position:fixed;top:0;left:0;width:100%;height:100%'></div>"
            "<script>setTimeout(() => document.getElementById('drawer').remove(), 400)</script>")
    with served(body) as browser:
        browser.press(Page.go)
        assert browser.page.evaluate("document.body.dataset.clicked") == "yes"


def test_a_button_under_a_fixed_footer_is_scrolled_clear_and_pressed() -> None:
    body = (f"<div style='height:690px'></div><button {CLICKED}>Go</button><div style='height:2000px'></div>"
            "<div id='footer' style='position:fixed;bottom:0;left:0;width:100%;height:60px;background:white'>Save</div>")
    with served(body) as browser:
        browser.press(Page.go)
        assert browser.page.evaluate("document.body.dataset.clicked") == "yes"
