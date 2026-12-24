from __future__ import annotations

import _changes_support as ch
import _overview_support as ov
import _tui_support as support
import pytest

from groom import state
from groom.models import WorkflowState
from groom.tui.breakdown import breakdown_rows, headings, row_line
from groom.tui.widgets.overview import OverviewTab

RUNNING = {"flow": "dev", "state": "build", "node": "judge", "wait_kind": "", "since_ts": 70.0, "elapsed_s": 30.0}


@pytest.fixture(autouse=True)
def _fleet():
    support.seed()
    yield
    state.WORKFLOWS.clear()


def served(**fields: object) -> support.FakeLink:
    link = support.FakeLink()
    link.get_replies[ov.URL] = ov.overview(**fields)
    return link


def names(rows: list) -> list[str]:
    return [row.name for row in rows]


def test_the_overview_shows_every_section_of_a_run_with_finished_work():
    async def scenario() -> None:
        link = served()
        async with ch.booted(link) as (app, pilot):
            await ov.open_overview(app, pilot, link)
            await support.until(lambda: ov.rows(app))
            for title in ("Cost so far", "Where the wall clock went", "Where the time and money went"):
                assert title in ov.said(app)
            for title in ("Models", "Run directory", "How it stopped", "failed:"):
                assert title in ov.said(app)

    ch.run(scenario)


def test_a_run_with_no_finished_node_shows_where_it_is_and_no_figures():
    async def scenario() -> None:
        link = served(finished=False)
        async with ch.booted(link) as (app, pilot):
            await ov.open_overview(app, pilot, link)
            await support.until(lambda: "No finished work yet" in ov.said(app))
            assert "Cost so far" not in ov.said(app)
            assert "Agent idle" in ov.said(app)
            assert "Branch" in ov.said(app)

    ch.run(scenario)


def test_a_failed_read_says_so_and_R_reads_again():
    async def scenario() -> None:
        link = support.FakeLink()
        async with ch.booted(link) as (app, pilot):
            await ov.open_overview(app, pilot, link)
            await support.until(lambda: "These figures could not be read" in ov.said(app))
            link.get_replies[ov.URL] = ov.overview()
            await pilot.press("R")
            await support.until(lambda: "Cost so far" in ov.said(app))

    ch.run(scenario)


def test_figures_are_read_again_when_the_run_moves_and_stay_when_that_read_fails():
    async def scenario() -> None:
        link = served()
        async with ch.booted(link) as (app, pilot):
            await ov.open_overview(app, pilot, link)
            await support.until(lambda: ov.rows(app))
            link.get_replies[ov.URL] = ov.overview(figures={**ov.FIGURES, "cost_usd": 99.0})
            frame = support.detail_frame(support.GLOBEX)
            frame["detail"]["figures_rev"] = 7
            link.push(frame)
            await support.until(lambda: "$99.00" in ov.said(app))
            asked = len(link.gets)
            del link.get_replies[ov.URL]
            link.push({"type": "summary", "run_id": "run-running"})
            await support.until(lambda: len(link.gets) > asked)
            await pilot.pause()
            assert "$99.00" in ov.said(app)

    ch.run(scenario)


def test_the_breakdown_changes_its_view_its_order_and_its_folds():
    async def scenario() -> None:
        link = served()
        async with ch.booted(link) as (app, pilot):
            await ov.open_overview(app, pilot, link)
            await support.until(lambda: ov.rows(app))
            assert "dev" in ov.rows(app)[1]
            await pilot.press("s")
            assert "review" in ov.rows(app)[1]
            await pilot.press("v")
            assert "implement" in ov.rows(app)[1]
            await pilot.press("v")
            assert "first-item" in ov.rows(app)[0]
            assert ov.rows(app)[-1].split()[0] == "Total"

    ch.run(scenario)


def test_the_tree_opens_to_the_running_node_and_a_fold_flips_it():
    data = ov.overview()
    rows = breakdown_rows(data, RUNNING, "flow", "time", frozenset(), True, 100.0)
    assert names(rows) == ["dev", "build", "judge  running", "implement", "review"]
    assert rows[2].cells[1] == "30s"
    shut = breakdown_rows(data, RUNNING, "flow", "time", frozenset({rows[1].key}), True, 100.0)
    assert names(shut) == ["dev", "build", "review"]
    idle = breakdown_rows(data, None, "flow", "cost", frozenset(), True, 100.0)
    assert names(idle) == ["review", "dev", "build"]


def test_the_item_view_marks_the_open_item_and_adds_up():
    rows = breakdown_rows(ov.overview(), RUNNING, "item", "time", frozenset(), True, 100.0)
    assert names(rows) == ["first-item", "second-item", "outside any work item", "Total"]
    assert [row.cells[-1] for row in rows] == ["done", "open", "—", "—"]


def test_an_item_unfolds_into_the_time_and_cost_of_its_own_steps():
    data = ov.overview()
    shut = breakdown_rows(data, None, "item", "time", frozenset(), True, 100.0)
    assert [row.opened for row in shut] == [False, False, False, None]
    assert shut[0].cells == ("2", "15m 0s", "60.0%", "$4.00", "32.0%", "0", "done")
    first = breakdown_rows(data, None, "item", "time", frozenset({shut[0].key}), True, 100.0)
    assert names(first) == ["first-item", "dev", "review", "second-item", "outside any work item", "Total"]
    assert [row.depth for row in first] == [0, 1, 1, 0, 0, 0]
    assert first[2].cells == ("2", "5m 0s", "33.3%", "$3.00", "75.0%", "0", "—")
    deeper = breakdown_rows(data, None, "item", "time", frozenset({shut[0].key, first[1].key}), True, 100.0)
    assert names(deeper)[:4] == ["first-item", "dev", "implement", "review"]
    outside = breakdown_rows(data, None, "item", "time", frozenset({shut[2].key}), True, 100.0)
    assert names(outside)[2:] == ["outside any work item", "resolve", "Total"]


def test_every_row_of_the_item_view_has_a_cell_under_each_heading():
    data = ov.overview()
    shut = breakdown_rows(data, None, "item", "time", frozenset(), True, 100.0)
    rows = breakdown_rows(data, None, "item", "time", frozenset(row.key for row in shut), True, 100.0)
    assert {len(row.cells) for row in rows} == {len(headings(data, "item", True)) - 1}


def test_an_item_whose_name_does_not_fit_keeps_it_whole_on_a_line_of_its_own():
    data = ov.overview()
    data["items"]["rows"][0]["work_id"] = "acme/checkout-refuses-an-expired-card"
    row = breakdown_rows(data, None, "item", "time", frozenset(), True, 100.0)[0]
    name, figures = str(row_line(row, 76)).split("\n")
    assert name == "▸ acme/checkout-refuses-an-expired-card"
    assert figures.split() == ["2", "15m", "0s", "60.0%", "$4.00", "32.0%", "0", "done"]
    assert len(figures) == 76
    assert "\n" not in str(row_line(row, 140))


def test_an_uncounted_items_outcome_stands_apart_from_its_retries():
    data = ov.overview()
    data["items"]["rows"][0]["outcome"] = "uncounted"
    line = str(row_line(breakdown_rows(data, None, "item", "time", frozenset(), True, 100.0)[0], 100))
    assert line.split()[-2:] == ["0", "uncounted"] and len(line) == 100


def test_enter_on_an_item_unfolds_its_steps():
    async def scenario() -> None:
        link = served()
        async with ch.booted(link) as (app, pilot):
            await ov.open_overview(app, pilot, link)
            await support.until(lambda: ov.rows(app))
            await pilot.press("v", "v")
            await support.until(lambda: "second" in ov.rows(app)[1])
            assert "a step's share is of its item" in str(app.screen.query_one("#overview-views").render())
            app.screen.query_one("#overview-breakdown").focus()
            await pilot.press("home", "enter")
            await support.until(lambda: "review" in ov.rows(app)[2])
            assert "dev" in ov.rows(app)[1] and "second" in ov.rows(app)[3]

    ch.run(scenario)


def test_the_node_view_compares_each_node_with_its_median():
    rows = breakdown_rows(ov.overview(), None, "node", "time", frozenset(), True, 100.0)
    assert [(row.name, row.cells[4], row.warn) for row in rows] == [("implement", "+150%", 4), ("judge", "—", -1)]


def test_an_ending_says_how_to_continue_the_run():
    ending = {
        "head": "The run failed", "text": "QA gave up.", "ending": "failed", "moment": "step:1",
        "command": "workhorse resume one", "container": False, "fact": "failed at qa",
    }

    async def scenario() -> None:
        state.WORKFLOWS[support.GLOBEX].state = WorkflowState.FINISHED
        link = served(ending=ending)
        async with ch.booted(link) as (app, pilot):
            await ov.open_overview(app, pilot, link)
            await support.until(lambda: "The run failed" in ov.said(app))
            assert "run this in a terminal: workhorse resume one" in ov.said(app)
            assert app.screen.query_one(OverviewTab).data is not None

    ch.run(scenario)


def test_a_server_from_before_the_steps_still_shows_its_items_and_says_to_restart_it():
    data = ov.overview()
    for row in (*data["items"]["rows"], data["items"]["outside"]):
        del row["flows"]
    data["flows"][0]["retries"] = 3

    async def scenario() -> None:
        link = support.FakeLink()
        link.get_replies[ov.URL] = data
        async with ch.booted(link) as (app, pilot):
            await ov.open_overview(app, pilot, link)
            await support.until(lambda: ov.rows(app))
            await pilot.press("v", "v")
            await support.until(lambda: "first-item" in ov.rows(app)[0])
            assert "restart groom serve" in str(app.screen.query_one("#overview-views").render())
            await pilot.press("enter")
            await pilot.pause()
            assert len(ov.rows(app)) == 4

    ch.run(scenario)
    first, *_, total = breakdown_rows(data, None, "item", "time", frozenset(), True, 100.0)
    assert (first.opened, first.cells[-2], total.cells[-2]) == (None, "—", "3")
