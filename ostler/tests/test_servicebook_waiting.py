"""A step waits on what a page shows, whatever the book says of the page."""

from __future__ import annotations

from contextlib import nullcontext
from types import SimpleNamespace
from typing import Any

import pytest

from ostler.servicebook import Actor, Part, Screen, pages
from ostler.servicebook.judging import Failed, NeverShown
from ostler.servicebook.pages import Open, Pages
from ostler.servicebook.seen import Seen, read_snapshot
from ostler.servicebook.values import View


class Newsstand(Screen):
    path = "/"
    news = Part("table", "News")


class Still:
    """A browser's page on which nothing happens while the player waits."""

    def wait_for_timeout(self, _: float) -> None:
        return


class Newspaper(Pages):
    """Pages over what a test says the browser shows, one snapshot a look, the last one staying."""

    def __init__(self, player: Any, shown: list[str]) -> None:
        super().__init__(player)
        self.shown_next, self.looks = shown, 0

    def opened(self, of: Any, actor: Any, sends: Any = None) -> Any:
        return Open(None, Still(), of)

    def window(self, account: Any) -> Any:
        return Open(None, Still(), Newsstand)

    def snapshot(self, window: Any) -> list[Seen]:
        self.looks += 1
        return read_snapshot(self.shown_next.pop(0) if len(self.shown_next) > 1 else self.shown_next[0])


def newspaper(shown: list[str], *, scenario: bool) -> tuple[Newspaper, list[Failed]]:
    aside: list[Failed] = []

    def past(error: Failed) -> View:
        if not scenario or error.view is None:
            raise error
        aside.append(error)
        return error.view

    player = SimpleNamespace(account=lambda _: SimpleNamespace(known=dict), asked=lambda *_: None, past=past, aside=None,
                             judge=SimpleNamespace(outcomes=None), library=None, scenario=scenario, setting_up=nullcontext)
    return Newspaper(player, shown), aside


OLD, NEW = '- heading "Old"', '- heading "Old"\n- heading "Late"'


def test_a_scenario_waits_on_what_the_page_shows_though_the_book_disagrees(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pages, "SHOWS_SECONDS", 0.2)
    paper, aside = newspaper([OLD, OLD, NEW], scenario=True)

    view = paper.watch(Newsstand, Actor("reader"), lambda page: page.seen.has("heading", "Late"), 5, "5 seconds")

    assert view.seen is not None and view.seen.has("heading", "Late")
    assert [each.mismatch.book for each in aside] == ['shows table "News", and names no heading "Old", heading "Late"']


def test_a_page_that_never_shows_what_the_manual_says_is_told_as_never_shown() -> None:
    paper, aside = newspaper([f"{OLD}\n- text: Printed on Monday"], scenario=True)

    with pytest.raises(NeverShown) as waited:
        paper.watch(Newsstand, Actor("reader"), lambda page: page.seen.has("heading", "Late"), 0.3, "0.3 seconds")
    assert 'heading "Old"' in waited.value.mismatch.service
    assert "Printed on Monday" in waited.value.mismatch.service
    with pytest.raises(AttributeError):
        paper.watch(Newsstand, Actor("reader"), lambda page: page.events, 0.3, "0.3 seconds")

    assert aside == []


def test_a_journey_with_no_manual_stops_where_the_page_leaves_the_book(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pages, "SHOWS_SECONDS", 0.2)
    paper, _aside = newspaper([NEW], scenario=False)

    with pytest.raises(Failed) as stopped:
        paper.watch(Newsstand, Actor("reader"), lambda page: page.seen.has("heading", "Late"), 5, "5 seconds")

    assert not isinstance(stopped.value, NeverShown)
