"""Every option of the shared list, chosen in the terminal's command palette."""
from __future__ import annotations

import _activity_support as ac
import _changes_support as changes
import _history_support as hs
import _tui_support as support
import pytest
from _pane_support import booted, open_run, run
from textual.command import CommandList, CommandPalette
from textual.pilot import Pilot
from textual.widgets import Static

from groom import state
from groom.options import OPTIONS
from groom.tui.app import SCREENS, GroomTui
from groom.tui.commands import NO_RUN_TEXT, RunCommands
from groom.tui.screens.history import HistoryScreen
from groom.tui.widgets.overview import OverviewTab
from groom.tui.widgets.picker import Picker
from groom.tui.widgets.search import ActivitySearch


@pytest.fixture(autouse=True)
def _fleet():
    support.seed()
    yield
    state.WORKFLOWS.clear()


def _link() -> support.FakeLink:
    link = hs.stock()
    changes.serve(link)
    ac.serve(link)
    return link


async def _choose(app: GroomTui, pilot: Pilot, name: str) -> None:
    await pilot.press("ctrl+p")
    await support.until(lambda: isinstance(app.screen, CommandPalette))
    found = [command for label, _, command in RunCommands(app).listed() if label == name]
    assert len(found) == 1, f"{name} is listed {len(found)} times"
    await pilot.press("escape")
    await support.until(lambda: not isinstance(app.screen, CommandPalette))
    app.call_later(found[0])
    await pilot.pause()


def _notes(app: GroomTui) -> list[str]:
    return [str(note.message) for note in app._notifications]


def test_the_terminal_lists_every_screen_tab_and_action_once_and_has_a_place_for_each():
    async def scenario() -> None:
        async with booted(_link()) as (app, _pilot):
            commands = RunCommands(app)
            names = [name for name, _, _ in commands.listed()]
            assert len(names) == len(set(names)) == sum(len(group) for group in OPTIONS)
            assert set(commands.handlers()) == {one.id for one in OPTIONS.actions}
            assert {"runs", *SCREENS} == {one.id for one in OPTIONS.screens}
            assert set(app.pane.run_tabs) == {one.id for one in OPTIONS.tabs}

    run(scenario)


@pytest.mark.parametrize("screen", [one for one in OPTIONS.screens if one.id != "runs"], ids=lambda one: one.id)
def test_a_screen_command_opens_the_screen_and_open_runs_comes_back(screen):
    async def scenario() -> None:
        async with booted(_link()) as (app, pilot):
            await _choose(app, pilot, f"Open {screen.label}")
            await support.until(lambda: isinstance(app.screen, SCREENS[screen.id]))
            await _choose(app, pilot, "Open Runs")
            await support.until(lambda: app.screen is app.main)

    run(scenario)


@pytest.mark.parametrize("tab", OPTIONS.tabs, ids=lambda one: one.id)
def test_a_tab_command_shows_the_tab_of_the_open_run(tab):
    async def scenario() -> None:
        link = _link()
        async with booted(link) as (app, pilot):
            await open_run(app, pilot, link)
            await _choose(app, pilot, f"Show {tab.label} tab")
            await support.until(lambda: app.pane.tab == tab.id)

    run(scenario)


def _filters(app: GroomTui):
    return app.pane.activity_tab.filters


async def _rescanned(app, link):
    await support.until(lambda: link.posts == ["/refresh"])


async def _answering(app, link):
    await support.until(lambda: app.focused in [block.answer_box for block in app.pane.blocks()])


async def _folded(app, link):
    await support.until(lambda: app.pane.gates.folded)


async def _read_again(app, link):
    tab = app.pane.query_one(OverviewTab)
    await support.until(lambda: link.gets.count(tab.subject.api("overview")) > 1)


async def _problems(app, link):
    await support.until(lambda: _filters(app).problems)


async def _next_problem(app, link):
    await support.until(lambda: app.pane.activity_tab.selected in (ac.BUILD, ac.CHURN))


async def _searching(app, link):
    await support.until(lambda: isinstance(app.focused, ActivitySearch))


async def _picking(app, link):
    await support.until(lambda: isinstance(app.screen, Picker))


async def _steps(app, link):
    await support.until(lambda: _filters(app).steps)


async def _logs(app, link):
    await support.until(lambda: _filters(app).logs)


async def _on_activity(app, link):
    await support.until(lambda: app.pane.tab == "activity" and app.pane.activity_tab.timeline is not None)


async def _following(app, link):
    await _on_activity(app, link)
    await support.until(lambda: app.pane.activity_tab.listing.follow.on)


async def _raw(app, link):
    await support.until(lambda: app.pane.activity_tab.raw)


async def _branch(app, link):
    await support.until(lambda: app.pane.diff_tab.branch_view == "branch" and app.pane.tab == "diff")


EFFECTS = {
    "rescan": _rescanned, "answer": _answering, "fold-gates": _folded, "read-again": _read_again,
    "problems": _problems, "next-problem": _next_problem, "search": _searching, "work-item": _picking,
    "steps": _steps, "logs": _logs, "clear-filters": _on_activity, "live": _following, "raw": _raw,
    "diff-view": _branch, "checkout": _picking,
}
ON_A_GATE = ("answer", "fold-gates")


@pytest.mark.parametrize("action", OPTIONS.actions, ids=lambda one: one.id)
def test_an_action_command_works_from_the_overview_before_any_other_tab_was_read(action):
    async def scenario() -> None:
        link = _link()
        async with booted(link) as (app, pilot):
            await open_run(app, pilot, link, support.ACME if action.id in ON_A_GATE else support.GLOBEX)
            await _choose(app, pilot, action.label)
            await EFFECTS[action.id](app, link)

    run(scenario)


def test_a_run_command_with_no_run_open_asks_for_one():
    async def scenario() -> None:
        async with booted(_link()) as (app, pilot):
            await _choose(app, pilot, "Show the problems")
            await support.until(lambda: NO_RUN_TEXT in _notes(app))

    run(scenario)


def test_answering_a_run_with_no_gate_says_so():
    async def scenario() -> None:
        link = _link()
        async with booted(link) as (app, pilot):
            await open_run(app, pilot, link)
            await _choose(app, pilot, "Answer the gate")
            await support.until(lambda: "This run has no gate to answer." in _notes(app))

    run(scenario)


def test_on_history_a_tab_command_acts_on_the_ended_run_open_there():
    async def scenario() -> None:
        link = _link()
        async with booted(link) as (app, pilot):
            screen = await hs.opened(app, pilot)
            await pilot.press("enter")
            await support.until(lambda: screen.pane.subject is not None)
            await _choose(app, pilot, "Show Activity tab")
            await support.until(lambda: screen.pane.tab == "activity")
            assert isinstance(app.screen, HistoryScreen)
            assert app.pane.tab != "activity"
            await _choose(app, pilot, "Show Diff tab")
            await support.until(lambda: "This run has no Diff to show." in _notes(app))

    run(scenario)


def test_choosing_a_run_from_another_screen_goes_back_to_runs_and_opens_it():
    async def scenario() -> None:
        link = _link()
        async with booted(link) as (app, pilot):
            await open_run(app, pilot, link)
            await _choose(app, pilot, "Open Settings")
            await support.until(lambda: app.screen is not app.main)
            await pilot.press("ctrl+p")
            await support.until(lambda: isinstance(app.screen, CommandPalette))
            await pilot.press(*"acme")
            await support.until(lambda: "acme" in str(app.screen.query_one(CommandList).get_option_at_index(0).prompt))
            await pilot.press("enter")
            await support.until(lambda: app.screen is app.main and app.store.selected == support.ACME)
            assert app.query_one("#head", Static) is not None

    run(scenario)
