"""A page of a test's own, opened in a real browser, and one act of a book played on it."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from ostler.servicebook import Interaction, Screen
from ostler.servicebook.acting import act
from ostler.servicebook.browsing import Open, open_in
from ostler.servicebook.seen import acts


@contextmanager
def shown(browser: Any, page: str) -> Iterator[Open]:
    opened = open_in(browser, [])
    opened.page.set_default_timeout(3000)
    opened.page.set_content(page)
    yield opened
    opened.context.close()


def doing(screen: type[Screen], *touches: Any) -> type[Interaction]:
    return type("Doing", (Interaction,), {"on": screen, "touches": touches})


def play(window: Open, screen: type[Screen], *touches: Any, **sends: Any) -> None:
    of = doing(screen, *touches)
    window.expect(acts(of), sends)
    act(window.page, of, None, sends)
