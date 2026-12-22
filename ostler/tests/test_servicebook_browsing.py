"""A browser drops what it is loading when the machine's network changes. The page opens again, and no act is repeated."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from ostler.servicebook.browsing import RELOADS, Open, browsing

ADDRESS = "/order"
MOVED = "net::ERR_NETWORK_CHANGED"


class Tab:
    """A page whose loads each lose what the test says, the last load staying."""

    url = ADDRESS

    def __init__(self, loads: list[str | None], document: bool = False) -> None:
        self.loads, self.document, self.went = loads, document, 0
        self.window = Open(None, self)

    def goto(self, _: str) -> None:
        failure = self.loads[min(self.went, len(self.loads) - 1)]
        self.went += 1
        if failure and self.document:
            raise RuntimeError(failure)
        self.window.lose(SimpleNamespace(method="GET", url="/assets/order.js", failure=failure))

    def wait_for_timeout(self, _: float) -> None:
        pass


def looks(window: Open, most: int = 20) -> None:
    for _, _ in zip(range(most), browsing(window, 60), strict=False):
        pass


def test_a_page_that_lost_a_script_to_the_network_is_opened_again() -> None:
    tab = Tab([MOVED, MOVED, None])
    tab.window.visit(ADDRESS)
    looks(tab.window)

    assert (tab.went, tab.window.lacks()) == (3, "")


def test_a_page_that_keeps_losing_is_opened_a_few_times_and_says_what_it_lacks() -> None:
    tab = Tab([MOVED])
    tab.window.visit(ADDRESS)
    looks(tab.window)

    assert tab.went == 1 + RELOADS
    assert "/assets/order.js" in tab.window.lacks()


def test_a_page_whose_own_document_was_lost_is_asked_for_again() -> None:
    tab = Tab([MOVED, None], document=True)
    tab.window.visit(ADDRESS)

    assert tab.went == 2


@pytest.mark.parametrize("failure", ["net::ERR_CONNECTION_REFUSED", "net::ERR_ABORTED"])
def test_a_script_the_app_failed_to_serve_is_left_for_the_book_to_judge(failure: str) -> None:
    tab = Tab([failure])
    tab.window.visit(ADDRESS)
    looks(tab.window)

    assert (tab.went, tab.window.lacks()) == (1, "")


def test_a_page_somebody_acted_on_is_never_loaded_again() -> None:
    tab = Tab([None])
    tab.window.visit(ADDRESS)
    tab.window.expect([], {})
    lost: Any = SimpleNamespace(method="POST", url="/orders", failure=MOVED)
    tab.window.lose(lost)
    looks(tab.window)

    assert tab.went == 1
    assert "POST /orders" in tab.window.lacks()


def request(address: str, *, by: object = None, kind: str = "fetch", method: str = "GET") -> SimpleNamespace:
    return SimpleNamespace(method=method, url=address, service_worker=by, resource_type=kind)


def answer(sent: SimpleNamespace, content: str) -> SimpleNamespace:
    return SimpleNamespace(request=sent, url=sent.url, headers={"content-type": content})


def test_a_file_a_worker_stores_for_later_is_no_call_of_the_app() -> None:
    window = Open(None, None)
    for address, content in (("/assets/order.js", "text/javascript; charset=utf-8"), ("/order.css", "text/css"), ("/logo", "image/png")):
        sent = request(address, by="worker")
        window.keep(sent)
        window.hear(answer(sent, content))

    assert window.asked == []


@pytest.mark.parametrize(("address", "content", "calls"), [
    ("/fonts/plain.ttf", "application/octet-stream", []), ("/fonts/plain.ttf", "", []),
    ("/report", "application/octet-stream", [("GET", "/report")]),
])
def test_a_file_served_with_no_type_of_its_own_is_known_by_its_name(address: str, content: str, calls: list[tuple[str, str]]) -> None:
    window = Open(None, None)
    sent = request(address, by="worker")
    window.keep(sent)
    window.hear(answer(sent, content))

    assert window.asked == calls


@pytest.mark.parametrize(("address", "calls"), [
    ("https://acme.example.com/fonts/plain.ttf?v=2", []),
    ("https://acme.example.com/orders", [("GET", "https://acme.example.com/orders")]),
])
def test_a_font_the_page_fetches_to_draw_with_is_no_call_of_the_app(address: str, calls: list[tuple[str, str]]) -> None:
    window = Open(None, None)
    window.keep(request(address))

    assert window.asked == calls


def test_an_address_a_worker_asks_again_after_the_page_is_no_second_call() -> None:
    window = Open(None, None)
    window.keep(request("/sign-in", method="POST"))
    again = request("/sign-in", by="worker")
    window.keep(again)
    window.hear(answer(again, "application/json"))

    assert window.asked == [("POST", "/sign-in")]


def test_a_call_only_a_worker_makes_is_still_a_call_of_the_app() -> None:
    window = Open(None, None)
    sent = request("/api/prices?day=1", by="worker")
    window.keep(sent)
    window.hear(answer(sent, "application/json"))

    assert window.asked == [("GET", "/api/prices")]
