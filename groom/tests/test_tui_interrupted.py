from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from typing import Any

import _activity_support as activity_support
import _overview_support as overview_support
import _pane_support as pane
import _tui_support as support
import pytest
from textual.widgets import OptionList

from groom import projection, state
from groom.models import RunTelemetry
from groom.tui.app import GroomTui
from groom.tui.widgets.activity import ActivityTab
from groom.tui.widgets.overview import OverviewTab
from groom.tui.widgets.reading import ReadingPane


@pytest.fixture(autouse=True)
def _groom() -> Iterator[None]:
    support.seed()
    state.RUNS.clear()
    yield
    state.RUNS.clear()
    state.WORKFLOWS.clear()


def _running_tel(run_id: str, now: float) -> RunTelemetry:
    return RunTelemetry(
        run_id=run_id,
        first_seen_ts=now - 60.0,
        last_beat_ts=now - 1.0,
        current_node="review",
    )


def _interrupted_tel(run_id: str, now: float) -> RunTelemetry:
    return RunTelemetry(
        run_id=run_id,
        first_seen_ts=now - 60.0,
        last_beat_ts=now - 1.0,
        current_node="review",
        terminal="interrupted",
        terminal_ts=now,
        interrupt_cause="SIGINT",
    )


async def _until(predicate: Callable[[], Any]) -> None:
    await asyncio.wait_for(support.until(predicate), timeout=3.0)


def test_open_tabs_update_when_running_run_is_interrupted() -> None:
    async def scenario() -> None:
        now = 1_700_000_000.0
        state.RUNS["run-running"] = _running_tel("run-running", now)
        running_overview = overview_support.overview(finished=False, ending=None)
        interrupted_overview = overview_support.overview(
            finished=True,
            ending={
                "ending": "interrupted",
                "head": "Ended at review: interrupted by SIGINT",
                "fact": "interrupted at review",
                "text": "The run paused.",
                "moment": "",
                "command": "",
                "container": False,
                "gone": False,
                "unrecorded": False,
            },
        )
        running_activity = activity_support.activity()
        interrupted_activity = activity_support.activity(
            rows=[
                activity_support.row(activity_support.PLAN, "plan", "done", 100.0, "planned"),
                activity_support.row(activity_support.REVIEW, "review", "interrupted", 300.0, "stopped"),
            ],
            items=[
                activity_support.item(
                    "second-item",
                    "uncounted",
                    False,
                    activity_support.part("interrupted", {"kind": "turn", "key": activity_support.REVIEW, "ts": 300.0}),
                )
            ],
        )
        turn_body = {
            "kind": "turn",
            "head": {"node": "review", "status": "running", "started_ts": 300.0, "ended_ts": None},
            "entries": [],
        }

        link = support.FakeLink()
        link.get_replies = {
            overview_support.URL: running_overview,
            f"{activity_support.URL}?items=20": running_activity,
            f"{activity_support.URL}?skip=0": running_activity,
            f"{activity_support.URL}/{activity_support.REVIEW}": turn_body,
        }
        async with pane.booted(link) as (app, pilot):
            await pane.open_run(app, pilot, link)
            await _until(lambda: app.query_one(OverviewTab).data is not None)
            await pilot.press("t")
            await _until(lambda: app.query_one(ActivityTab).timeline is not None)
            await _until(lambda: app.query_one(ReadingPane).key == activity_support.REVIEW)
            timeline = app.query_one(ActivityTab).timeline
            assert timeline is not None
            assert timeline.running is True

            interrupted = _interrupted_tel("run-running", now + 1)
            state.RUNS["run-running"] = interrupted
            link.get_replies[overview_support.URL] = interrupted_overview
            link.get_replies[f"{activity_support.URL}?items=20"] = interrupted_activity
            link.get_replies[f"{activity_support.URL}?skip=0"] = interrupted_activity
            wf = state.WORKFLOWS[support.GLOBEX]
            run_msg = projection.run_message(wf, interrupted)
            detail_msg = projection.detail_message(wf, interrupted)
            current_detail = app.store.detail
            assert current_detail is not None
            detail_msg["detail"]["figures_rev"] = current_detail.get("figures_rev")
            detail_msg["detail"]["activity_rev"] = current_detail.get("activity_rev")
            link.push(run_msg)
            link.push(detail_msg)
            await pilot.pause()

            def _timeline_stopped() -> bool:
                current = app.query_one(ActivityTab).timeline
                return current is not None and not current.running

            await _until(_timeline_stopped)
            assert "Following" not in pane.plain(app, "#activity-bar")
            assert "running" not in pane.plain(app, "#reading-head").lower()

            await pilot.press("o")

            def _overview_ended() -> bool:
                data = app.query_one(OverviewTab).data
                return data is not None and data.get("ending") is not None

            await _until(_overview_ended)
            assert "interrupted" in overview_support.said(app).lower()

    pane.run(scenario)


def test_reconnect_accepts_lower_fleet_version_after_server_restart() -> None:
    async def scenario() -> None:
        link = support.FakeLink()
        app = GroomTui(link)
        async with app.run_test(size=(140, 50)) as pilot:
            running_state = support.state_frame()
            running_state["v"] = 500
            link.push(running_state)
            await _until(lambda: app.query_one("#runs", OptionList).option_count == 3)
            assert app.store.fleet_v == 500

            state.RUNS["run-running"] = _interrupted_tel("run-running", 1_700_000_000.0)
            restarted_state = projection.state_message(list(state.WORKFLOWS.values()))
            restarted_state["v"] = 1
            link.drop()
            await _until(lambda: link.opens >= 2)
            link.push(restarted_state)
            await _until(lambda: app.store.fleet_v == 1)
            await pilot.pause()
            rows_by_id = {row["id"]: row for row in app.store.runs}
            assert rows_by_id[support.GLOBEX]["status"] == "interrupted"
            assert rows_by_id[support.GLOBEX]["state"] == "finished"

    pane.run(scenario)


def test_overview_hides_stale_ending_banner_while_run_is_alive() -> None:
    async def scenario() -> None:
        now = 1_700_000_000.0
        state.RUNS["run-running"] = _running_tel("run-running", now)
        stale_ending = {
            "ending": "interrupted",
            "head": "Ended at verify: interrupted by KeyboardInterrupt",
            "fact": "interrupted at verify",
            "text": "The run paused.",
            "moment": "",
            "command": "",
            "container": False,
            "gone": False,
            "unrecorded": False,
        }
        link = support.FakeLink()
        link.get_replies = {
            overview_support.URL: overview_support.overview(finished=False, ending=stale_ending),
        }
        async with pane.booted(link) as (app, pilot):
            await pane.open_run(app, pilot, link)
            await _until(lambda: app.query_one(OverviewTab).data is not None)
            assert "ended at verify" not in overview_support.said(app).lower()

            interrupted = _interrupted_tel("run-running", now + 1)
            state.RUNS["run-running"] = interrupted
            link.get_replies[overview_support.URL] = overview_support.overview(finished=True, ending=stale_ending)
            wf = state.WORKFLOWS[support.GLOBEX]
            link.push(projection.run_message(wf, interrupted))
            link.push(projection.detail_message(wf, interrupted))
            await pilot.pause()

            def _banner_shown() -> bool:
                return "ended at verify" in overview_support.said(app).lower()

            await _until(_banner_shown)

    pane.run(scenario)
