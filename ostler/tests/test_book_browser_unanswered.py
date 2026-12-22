"""A page that never gets the answer a step waits on: the error says what became of the request."""

from __future__ import annotations

import pytest
from playwright.sync_api import TimeoutError as NoAnswer

from ostler.book.browser import Browser
from ostler.book.wanted import answer

BLANK = "about:blank"
HOST = "http://shop.example.com"


@pytest.mark.parametrize(("sends", "told"), [
    pytest.param("/list", f"GET {HOST}/list failed with net::ERR_FAILED", id="the call failed"),
    pytest.param("/people", f"the page never sent the request waited on. It sent: GET {HOST}/people was answered 200", id="it never asked"),
])
def test_a_wait_without_an_answer_says_what_became_of_the_request(sends: str, told: str) -> None:
    browser = Browser(BLANK, lang_query=None, hang_guard=1_500)
    browser.start()
    try:
        browser.page.route("**/*", lambda route: route.fulfill(body="ok") if route.request.url != f"{HOST}/list" else route.abort())
        browser.page.goto(HOST)
        with pytest.raises(NoAnswer) as cut, browser.answered(answer("GET", "/list")):
            browser.page.evaluate("path => fetch(path).then(r => r.text(), () => '')", sends)
    finally:
        browser.stop()

    assert cut.value.__notes__ == [told]
