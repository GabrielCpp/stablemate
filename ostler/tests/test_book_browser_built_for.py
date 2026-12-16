"""An app built with fixed addresses, played where it answers on others."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Iterator

import pytest

from ostler.book.browser import Browser
from ostler.book.errors import BookError

APP = "http://app.example.test:5173"
LOGIN = "http://login.example.test:18443"


class Pages(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.headers["Host"] == LOGIN.removeprefix("http://"):
            self.send_response(302)
            self.send_header("Location", f"{APP}/signed-in")
            self.end_headers()
            return
        body = b"<script>fetch('/api/events')</script>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture
def answers() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_a_sign_in_returns_to_the_address_the_app_was_built_for_and_its_calls_count_as_the_apps(answers: str) -> None:
    browser = Browser(APP, lang_query=None, built_for={APP: answers, LOGIN: answers})
    browser.start()
    try:
        browser.watching("/api", (answers,))
        with browser.page.expect_response("**/api/events"):
            browser.page.goto(LOGIN)

        assert browser.page.url == f"{APP}/signed-in"
        assert [request.url for request in browser._seen] == [f"{APP}/api/events"]
    finally:
        browser.stop()


def test_an_address_with_no_scheme_is_refused_by_name() -> None:
    with pytest.raises(BookError, match="localhost:5173"):
        Browser(APP, built_for={"localhost:5173": APP})
