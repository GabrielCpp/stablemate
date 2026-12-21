"""The TUI finds a run by what it worked on: the run list, History and the command palette, by keyboard."""
from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine

import _history_support as hs
import _tui_support as support
import pytest
from textual.command import CommandPalette, CommandList
from textual.widgets import OptionList

from groom import state
from groom.tui.screens.history import HistoryScreen

STORY = "S-77"
LABELS = {"labels": [["mode", "dev"], ["story", STORY]], "places": ["acme@epic/A-1"]}
AGED = hs.ended("run-aged", ended_ts=hs.NOW - 40 * hs.DAY, **LABELS)
ALL = f"{hs.URL}?archives=1"


@pytest.fixture(autouse=True)
def _fleet():
    support.seed()
    yield
    state.WORKFLOWS.clear()


def _run(scenario: Callable[[], Coroutine[None, None, None]]) -> None:
    asyncio.run(scenario())


def _stock() -> support.FakeLink:
    recent = [hs.ended("run-a", **LABELS), hs.ended("run-b", repo="globex")]
    link = hs.stock(*recent, AGED)
    link.get_replies[hs.URL] = hs.history(*recent) | {"older": [AGED]}
    link.get_replies[ALL] = hs.history(*recent, AGED) | {"older": []}
    return link


def _cells(screen: HistoryScreen, run: str) -> list[str]:
    return [str(cell) for cell in screen.table.get_row(run)]


def test_the_run_list_finds_a_live_run_by_its_story_and_shows_the_label():
    async def scenario() -> None:
        link = support.FakeLink()
        async with hs.booted(link) as (app, pilot):
            frame = support.state_frame()
            next(row for row in frame["runs"] if row["id"] == support.GLOBEX).update(LABELS)
            link.push(frame)
            runs = app.query_one("#runs", OptionList)
            await support.until(lambda: runs.option_count == 3)
            await pilot.press("slash", *STORY.lower())
            await support.until(lambda: runs.option_count == 1)
            row = str(runs.get_option_at_index(0).prompt)
            assert "author-globex" in row and f"story {STORY}" in row

    _run(scenario)


def test_history_names_the_label_that_matched_and_a_shows_the_matches_older_than_the_range():
    async def scenario() -> None:
        async with hs.booted(_stock()) as (app, pilot):
            screen = await hs.opened(app, pilot)
            await pilot.press("slash", *STORY)
            await support.until(lambda: hs.ids(screen) == ["run-a"])
            assert f"story {STORY}" in _cells(screen, "run-a")
            assert hs.said(screen, "#history-note") == "1 older run matches. Press a to show it."
            await pilot.press("enter", "a")
            await support.until(lambda: hs.ids(screen) == ["run-a", "run-aged"])
            assert hs.said(screen, "#history-note") == ""
            await pilot.press("c")
            await support.until(lambda: hs.ids(screen) == ["run-a", "run-b"])
            assert "Matched" not in [str(column.label) for column in screen.table.ordered_columns]

    _run(scenario)


def test_a_filter_that_matches_only_older_runs_points_at_them():
    async def scenario() -> None:
        link = _stock()
        link.get_replies[hs.URL] = hs.history(hs.ended("run-b")) | {"older": [AGED]}
        async with hs.booted(link) as (app, pilot):
            screen = await hs.opened(app, pilot, rows=1)
            await pilot.press("slash", *STORY)
            await support.until(lambda: hs.ids(screen) == [])
            assert hs.said(screen, "#history-note") == "1 older run matches. Press a to show it."

    _run(scenario)


@pytest.mark.parametrize("from_history", [False, True])
def test_the_palette_offers_an_ended_run_older_than_the_range_and_opens_it_in_history(from_history: bool):
    async def scenario() -> None:
        async with hs.booted(_stock()) as (app, pilot):
            if from_history:
                await hs.opened(app, pilot)
            await pilot.press("ctrl+p")
            await support.until(lambda: isinstance(app.screen, CommandPalette) and app.screen.is_mounted)
            await pilot.press(*"run-aged")
            listing = app.screen.query_one(CommandList)
            await support.until(lambda: any("run-aged" in str(option.prompt) for option in listing.options))
            await pilot.press("enter")
            screen = await hs.screen_of(app)
            await support.until(lambda: screen.opened == "run-aged")
            assert screen.view.filters.archives
            assert "run-aged" in hs.ids(screen)

    _run(scenario)


def test_the_palette_says_which_label_matched():
    async def scenario() -> None:
        from groom.tui.widgets.palette import FleetProvider

        async with hs.booted(_stock()) as (app, _pilot):
            provider = FleetProvider(app.screen, None)
            hits = [str(hit.text) async for hit in provider.search(STORY)]
            assert len(hits) == 2
            assert all(hit.startswith("ended") and hit.endswith(f"story {STORY}") for hit in hits)

    _run(scenario)
