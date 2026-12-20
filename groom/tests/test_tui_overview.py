from __future__ import annotations

import _changes_support as ch
import _overview_support as ov
import _tui_support as support
import pytest

from groom import state
from groom.models import WorkflowState
from groom.tui.breakdown import breakdown_rows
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
