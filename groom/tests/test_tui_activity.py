from __future__ import annotations

import asyncio

import _activity_support as at
import _pane_support as pane
import _tui_support as support
import pytest
from textual.widgets import Input

from groom import state
from groom.tui.link import LinkError
from groom.tui.widgets.picker import Picker

RAW = "/api/run/run-running/records"


@pytest.fixture(autouse=True)
def _fleet():
    support.seed()
    yield
    state.WORKFLOWS.clear()


def test_the_tab_opens_on_the_newest_turn_and_reads_it():
    async def scenario() -> None:
        link = support.FakeLink()
        at.serve(link)
        async with at.opened(link) as (app, _):
            await support.until(lambda: "reviewing" in pane.visible_text(app))
            assert at.tab(app).listing.at == at.REVIEW
            assert "Following the newest" in at.text(app, "#activity-bar")
            assert at.text(app, "#reading-head").startswith("review")

    pane.run(scenario)


def test_moving_to_another_row_reads_it_and_pauses_until_back_to_live():
    async def scenario() -> None:
        link = support.FakeLink()
        at.serve(link)
        async with at.opened(link) as (app, pilot):
            await pilot.press("k")
            await support.until(lambda: "The build ran five times." in pane.visible_text(app))
            late = {"kind": "running", "key": "004-merge", "ts": 350.0}
            at.answer(link, at.activity(late))
            await at.push_rev(app, link, 7)
            await support.until(lambda: "1 new" in at.text(app, "#activity-bar"))
            assert at.tab(app).listing.at == at.CHURN
            link.get_replies[f"{at.URL}/004-merge"] = at.turn(at.REVIEW, at.said("merging"))
            await pilot.press("G")
            await support.until(lambda: "merging" in pane.visible_text(app))
            assert at.tab(app).listing.at == "004-merge"

    pane.run(scenario)


def test_what_came_next_opens_from_a_problem():
    async def scenario() -> None:
        link = support.FakeLink()
        at.serve(link)
        async with at.opened(link) as (app, pilot):
            await pilot.press("k")
            await support.until(lambda: at.tab(app).reading.next)
            await pilot.press("n")
            await support.until(lambda: "reviewing" in pane.visible_text(app))
            assert at.tab(app).listing.at == at.REVIEW

    pane.run(scenario)


def test_x_shows_only_the_problems_from_any_tab_and_again_shows_the_rest():
    async def scenario() -> None:
        link = support.FakeLink()
        at.serve(link)
        async with at.opened(link) as (app, pilot):
            await pilot.press("o")
            await support.until(lambda: app.pane.tab == "overview")
            await pilot.press("x")
            await support.until(lambda: app.pane.tab == "activity" and at.tab(app).filters.problems)
            await support.until(lambda: any("CHURN" in one for one in at.rows(app)))
            assert not any("review" in one for one in at.rows(app))
            await pilot.press("x")
            await support.until(lambda: any("review" in one for one in at.rows(app)))

    pane.run(scenario)


def test_search_narrows_the_rows_to_the_transcripts_that_match_and_escape_clears_it():
    async def scenario() -> None:
        link = support.FakeLink()
        at.serve(link)
        link.get_replies["/api/run/run-running/search?q=buried"] = {
            "run_id": "run-running", "query": "buried", "matches": [{"key": at.PLAN, "line": "a buried line"}],
        }
        async with at.opened(link) as (app, pilot):
            await pilot.press("slash", *"buried")
            await support.until(lambda: any("in transcript: a buried line" in one for one in at.rows(app)))
            assert not any("review" in one for one in at.rows(app))
            await pilot.press("escape")
            await support.until(lambda: any("review" in one for one in at.rows(app)))
            assert not app.query_one("#activity-search", Input).display
            assert at.tab(app).listing.has_focus

    pane.run(scenario)


def test_a_failed_search_says_so_and_keeps_matching_the_row_text():
    async def scenario() -> None:
        link = support.FakeLink()
        at.serve(link)
        async with at.opened(link) as (app, pilot):
            await pilot.press("slash", *"planned")
            await support.until(lambda: "could not be searched" in at.text(app, "#activity-note"))
            assert any("planned the work" in one for one in at.rows(app))

    pane.run(scenario)


def test_choosing_a_work_item_reads_the_older_ones_first_then_keeps_only_it():
    async def scenario() -> None:
        link = support.FakeLink()
        at.serve(link, older=3)
        link.get_replies[f"{at.URL}?skip=0"] = at.activity()
        async with at.opened(link) as (app, pilot):
            assert "3 older work items are not shown" in at.rows(app)[0]
            await pilot.press("i")
            await support.until(lambda: isinstance(app.screen, Picker))
            assert f"{at.URL}?skip=0" in link.gets
            await pilot.press("down", "down", "enter")
            await support.until(lambda: at.tab(app).filters.item == "first-item")
            assert not any("second-item" in one for one in at.rows(app))
            await pilot.press("c")
            await support.until(lambda: any("second-item" in one for one in at.rows(app)))

    pane.run(scenario)


def test_the_steps_and_logs_controls_add_their_rows():
    async def scenario() -> None:
        link = support.FakeLink()
        at.serve(link)
        logged = at.activity(at.entry("log", "log:1", 260.0, name="INFO build", result="compiled", level="INFO"))
        logged["rows"].pop()
        link.get_replies[f"{at.URL}?items=20&logs=1"] = link.get_replies[f"{at.URL}?skip=0&logs=1"] = logged
        async with at.opened(link) as (app, pilot):
            await pilot.press("l")
            await support.until(lambda: any("compiled" in one for one in at.rows(app)))
            await pilot.press("s", "g")
            at.tab(app).listing.highlighted = 0
            await pilot.press("enter")
            await support.until(lambda: any("▸ dev" in one for one in at.rows(app)))
            at.tab(app).listing.highlighted = 1
            await pilot.press("enter")
            await support.until(lambda: any("step 2" in one for one in at.rows(app)))

    pane.run(scenario)


def test_the_raw_view_lists_the_records_and_m_adds_the_metric_samples():
    async def scenario() -> None:
        link = support.FakeLink()
        at.serve(link)
        kept = {"id": 1, "ts": 1.0, "time": "00:00:01", "kind": "log", "node": "plan", "text": "compiled", "tone": "", "key": "a"}
        sample = {**kept, "id": 2, "kind": "metric", "text": "tokens: 4", "key": "b"}
        page = {"records": [kept], "total": 2, "metric_samples": 1, "metrics": False, "next": "9"}
        link.get_replies |= {
            f"{RAW}?metrics=0": page,
            f"{RAW}?metrics=0&before=9": {**page, "records": [{**kept, "key": "z", "text": "older line"}], "next": ""},
            f"{RAW}?metrics=1": {**page, "records": [sample, kept], "metrics": True, "next": ""},
        }
        async with at.opened(link) as (app, pilot):
            await pilot.press("w")
            await support.until(lambda: any("compiled" in one for one in at.options(app, "#raw-list")))
            assert "1 metric samples hidden" in at.text(app, "#raw-note")
            await pilot.press("down", "enter")
            await support.until(lambda: any("older line" in one for one in at.options(app, "#raw-list")))
            await pilot.press("m")
            await support.until(lambda: any("tokens: 4" in one for one in at.options(app, "#raw-list")))
            await pilot.press("w")
            await support.until(lambda: at.tab(app).listing.has_focus)

    pane.run(scenario)


@pytest.mark.parametrize(
    ("status", "expected"), [(0, "could not be read.\nThe Overview tab still works."), (410, "This archive's files are gone.")]
)
def test_a_first_read_that_fails_says_why(status, expected):
    class Refusing(support.FakeLink):
        async def get(self, path: str) -> dict:
            if path.startswith(at.URL):
                raise LinkError("refused", status)
            return await super().get(path)

    async def scenario() -> None:
        link = Refusing()
        async with pane.booted(link) as (app, pilot):
            await pane.open_run(app, pilot, link, support.GLOBEX)
            await pilot.press("t")
            await support.until(lambda: expected in at.text(app, "#activity-note"))

    pane.run(scenario)


def test_a_failed_refresh_keeps_the_rows_on_screen():
    async def scenario() -> None:
        link = support.FakeLink()
        at.serve(link)
        async with at.opened(link) as (app, _):
            before = at.rows(app)
            link.get_replies.clear()
            await at.push_rev(app, link, 7)
            await asyncio.sleep(0)
            assert at.rows(app) == before
            assert at.text(app, "#activity-note") == ""

    pane.run(scenario)


def test_a_turn_that_cannot_be_read_says_so_and_leaves_the_timeline():
    async def scenario() -> None:
        link = support.FakeLink()
        at.serve(link)
        del link.get_replies[f"{at.URL}/{at.REVIEW}"]
        async with at.opened(link) as (app, _):
            await support.until(lambda: "This turn could not be read." in at.text(app, "#reading-head"))
            assert at.rows(app)

    pane.run(scenario)


def test_terminal_codes_in_a_run_never_reach_the_screen():
    async def scenario() -> None:
        link = support.FakeLink()
        at.serve(link)
        reply = at.activity()
        reply["rows"][2]["result"] = pane.HOSTILE
        reply["items"][0]["work_id"] = pane.HOSTILE
        at.answer(link, reply)
        link.get_replies[f"{at.URL}/{at.REVIEW}"] = at.turn(at.REVIEW, at.said(pane.HOSTILE), prompt=pane.HOSTILE)
        async with at.opened(link) as (app, _):
            await support.until(lambda: "text" in pane.visible_text(app))
            assert "\x1b" not in pane.visible_text(app) + "".join(at.rows(app))

    pane.run(scenario)
