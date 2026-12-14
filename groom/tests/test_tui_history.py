from __future__ import annotations

import _history_support as hs
import _tui_support as support
import pytest

from groom import state
from groom.tui.link import LinkError


END = {"ending": "failed", "ending_label": "failed", "node": "plan", "failed": True, "ended_ts": hs.NOW}


@pytest.fixture(autouse=True)
def _groom():
    support.seed()
    yield
    state.WORKFLOWS.clear()


def test_history_lists_the_ended_runs_and_follows_the_server():
    async def scenario() -> None:
        link = hs.stock()
        async with hs.booted(link) as (app, pilot):
            screen = await hs.opened(app, pilot)
            assert hs.ids(screen) == ["run-a", "run-b"]
            assert "2 runs" in hs.said(screen, "#history-totals")
            link.get_replies[hs.URL] = hs.history(*hs.RUNS, hs.ended("run-c"))
            link.push(support.state_frame() | {"revs": {"dispatch": 0, "history": 7}})
            await support.until(lambda: screen.table.row_count == 3)

    hs.run(scenario)


def test_an_unread_history_says_so_and_r_retries():
    async def scenario() -> None:
        link = support.FakeLink()
        async with hs.booted(link) as (app, pilot):
            await pilot.press("H")
            screen = await hs.screen_of(app)
            await support.until(lambda: "could not be read" in hs.said(screen, "#history-note"))
            link.get_replies[hs.URL] = hs.history(*hs.RUNS)
            await pilot.press("R")
            await support.until(lambda: screen.table.row_count == 2)
            assert hs.said(screen, "#history-note") == ""

    hs.run(scenario)


def test_filters_narrow_the_list_stay_between_visits_and_clear():
    async def scenario() -> None:
        link = hs.stock()
        async with hs.booted(link) as (app, pilot):
            screen = await hs.opened(app, pilot)
            await pilot.press("w")
            await pilot.press("down", "enter")
            await support.until(lambda: hs.ids(screen) == ["run-b"])
            await pilot.press("escape")
            screen = await hs.opened(app, pilot, rows=1)
            assert "author (w)" in hs.said(screen, "#history-scope")
            await pilot.press("slash", *"zzz")
            await support.until(lambda: "No runs match" in hs.said(screen, "#history-note"))
            await pilot.press("enter", "c")
            await support.until(lambda: screen.table.row_count == 2)

    hs.run(scenario)


def test_the_range_with_archives_reads_them_and_opens_one_from_the_archive():
    async def scenario() -> None:
        old = hs.ended("run-old", archived=True, ended_ts=hs.NOW - 90 * hs.DAY)
        link = hs.stock(old)
        link.get_replies[f"{hs.URL}?archives=1"] = hs.history(old)
        async with hs.booted(link) as (app, pilot):
            screen = await hs.opened(app, pilot, rows=0)
            await support.until(lambda: "No runs match" in hs.said(screen, "#history-note"))
            await pilot.press("u", "down", "down", "enter")
            await support.until(lambda: hs.ids(screen) == ["run-old"])
            screen.table.focus()
            await pilot.press("enter")
            await support.until(lambda: "/api/archive/run-old/overview" in link.gets)
            assert "archived" in hs.said(screen, "#ended #head")

    hs.run(scenario)


def test_an_ended_run_opens_beside_the_list_and_escape_steps_back_out():
    async def scenario() -> None:
        link = hs.stock()
        async with hs.booted(link) as (app, pilot):
            screen = await hs.opened(app, pilot)
            await pilot.press("enter")
            await support.until(lambda: "/api/run/run-a/overview" in link.gets)
            assert screen.pane.display
            assert "Files" not in hs.said(screen, "#ended #tabs")
            await pilot.press("t")
            await support.until(lambda: screen.pane.activity_tab.has_focus_within)
            await pilot.press("escape")
            await support.until(lambda: screen.table.has_focus)
            await pilot.press("escape")
            await support.until(lambda: not screen.pane.display)
            await pilot.press("escape")
            await support.until(lambda: app.screen is app.main)

    hs.run(scenario)


def test_an_unreadable_summary_is_read_again_on_r():
    async def scenario() -> None:
        link = hs.stock(hs.ended("run-a", ready=False, unreadable=True))
        async with hs.booted(link) as (app, pilot):
            await hs.opened(app, pilot, rows=1)
            await pilot.press("R")
            await support.until(lambda: link.posts == [f"{hs.URL}/run-a/retry"] and link.gets.count(hs.URL) == 2)
            link.post_replies[f"{hs.URL}/run-a/retry"] = LinkError("refused")
            await pilot.press("R")
            await support.until(lambda: any("retry" in n.message for n in app._notifications))

    hs.run(scenario)


def test_a_live_pane_says_its_run_ended_and_h_opens_it_in_history():
    async def scenario() -> None:
        link = hs.stock(hs.ended("run-other"), hs.ended("run-running"))
        async with hs.booted(link) as (app, pilot):
            await hs.open_run(app, pilot, link)
            assert hs.plain(app, "#ended-strip") == ""
            link.push(hs.ended_detail(END))
            await support.until(lambda: "failed at plan. " in hs.plain(app, "#ended-strip"))
            app.history.filters = hs.HistoryFilters(workflow="author")
            await pilot.press("H")
            screen = await hs.screen_of(app)
            await support.until(lambda: screen.opened == "run-running")
            assert hs.ids(screen) == ["run-other", "run-running"]

    hs.run(scenario)


def test_a_failure_marks_history_until_it_is_looked_at():
    async def scenario() -> None:
        link = hs.stock()
        async with hs.booted(link) as (app, pilot):
            frame = support.state_frame()
            frame["runs"][2] |= {"status": "done", "ended": END | {"ended_ts": app.history.seen + 0.001}}
            link.push(frame)
            await support.until(lambda: "1 run failed (H)" in hs.plain(app, "#status"))
            await hs.opened(app, pilot)
            await pilot.press("escape")
            await support.until(lambda: app.screen is app.main)
            await support.until(lambda: "failed (H)" not in hs.plain(app, "#status"))

    hs.run(scenario)
