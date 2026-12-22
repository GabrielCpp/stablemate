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
