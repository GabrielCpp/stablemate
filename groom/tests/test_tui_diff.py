from __future__ import annotations

import asyncio
import re

import _changes_support as ch
import _tui_support as support
import pytest
from textual.widgets import OptionList

from groom import state
from groom.tui.route import route
from groom.tui.widgets.code import CodeView

CONTROLS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


@pytest.fixture(autouse=True)
def _fleet():
    support.seed()
    yield
    state.WORKFLOWS.clear()


def test_d_reads_the_diff_of_the_runs_first_checkout_and_lists_the_files_with_counts():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        async with ch.on_diff(link) as (app, pilot):
            assert link.gets[-2:] == [ch.route_diff(support.GLOBEX, ""), ch.route_diff(support.GLOBEX, ch.API)]
            assert app.pane.tab == "diff"
            assert ch.diff_tab(app).display
            assert ch.diff_rows(app) == ["src/app.py  +1 -1", "README.md  +2 -0"]
            assert ch.text_of(app, "#diff-repo") == "Checkout: api-service  (p to change, 2 in this run)"
            assert ch.text_of(app, "#diff-read").startswith("read ")
            assert "Diff]" in ch.text_of(app, "#tabs")
            await support.until(lambda: "+3 -1" in ch.text_of(app, "#tabs"))
            await support.until(lambda: "+new line" in ch.code_of(app, "#diff-view"))

    ch.run(scenario)


def test_highlighting_the_second_file_shows_its_diff_with_no_request():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        async with ch.on_diff(link) as (app, pilot):
            assert app.query_one("#diff-files", OptionList).has_focus
            asked = len(link.gets)
            await pilot.press("down")
            await support.until(lambda: "+# Title" in ch.code_of(app, "#diff-view"))
            assert "src/app.py" not in ch.code_of(app, "#diff-view")
            assert len(link.gets) == asked
            await pilot.press("up")
            await support.until(lambda: "+new line" in ch.code_of(app, "#diff-view"))

    ch.run(scenario)


def test_a_detail_push_keeps_the_diff_the_highlight_and_the_requests():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        async with ch.on_diff(link) as (app, pilot):
            await pilot.press("down")
            await support.until(lambda: "+# Title" in ch.code_of(app, "#diff-view"))
            before = ch.code_of(app, "#diff-view")
            asked = list(link.gets)
            seen = app.store.detail
            link.push(support.detail_frame(support.GLOBEX))
            await support.until(lambda: app.store.detail is not seen)
            await pilot.pause()
            assert link.gets == asked
            assert app.query_one("#diff-files", OptionList).highlighted == 1
            assert ch.code_of(app, "#diff-view") == before
            assert ch.diff_rows(app) == ["src/app.py  +1 -1", "README.md  +2 -0"]

    ch.run(scenario)


def test_each_press_of_d_reloads_the_diff():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        async with ch.on_diff(link) as (app, pilot):
            await pilot.press("d")
            await support.until(lambda: link.gets.count(ch.route_diff(support.GLOBEX, ch.API)) == 2)

    ch.run(scenario)


def test_an_empty_diff_says_there_are_no_changes():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        link.get_replies[ch.route_diff(support.GLOBEX, ch.API)] = ch.diff_reply()
        async with ch.booted(link) as (app, pilot):
            await ch.open_run(app, pilot, link)
            await pilot.press("d")
            await support.until(lambda: ch.text_of(app, "#diff-note") == "There are no uncommitted changes in this checkout.")
            assert ch.diff_rows(app) == []

    ch.run(scenario)


def test_a_failed_diff_says_why():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        del link.get_replies[ch.route_diff(support.GLOBEX, ch.API)]
        async with ch.booted(link) as (app, pilot):
            await ch.open_run(app, pilot, link)
            await pilot.press("d")
            await support.until(lambda: ch.text_of(app, "#diff-note").startswith("This diff could not be read."))
            assert ch.diff_rows(app) == []

    ch.run(scenario)


def test_the_loading_note_shows_while_the_diff_is_in_flight():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        link.holds[ch.route_diff(support.GLOBEX, ch.API)] = held = asyncio.Event()
        async with ch.booted(link) as (app, pilot):
            await ch.open_run(app, pilot, link)
            await pilot.press("d")
            await support.until(lambda: ch.route_diff(support.GLOBEX, ch.API) in link.gets)
            assert ch.text_of(app, "#diff-note") == "Reading the diff…"
            held.set()
            await support.until(lambda: ch.diff_rows(app))
            assert ch.text_of(app, "#diff-note") == ""

    ch.run(scenario)


def test_a_hostile_diff_reaches_the_widgets_without_control_bytes():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        hostile = (
            "diff --git a/bad\x9b31m.py b/bad\x9b31m.py\n--- a/bad\x9b31m.py\n+++ b/bad\x9b31m.py\n"
            "@@ -1 +1 @@\n-x\n+y\x1b]52;c;aGk=\x07z\x1b[2J\n"
        )
        link.get_replies[ch.route_diff(support.GLOBEX, ch.API)] = ch.diff_reply(hostile)
        async with ch.on_diff(link) as (app, pilot):
            await support.until(lambda: ch.code_of(app, "#diff-view"))
            assert ch.diff_rows(app) == ["bad.py  +1 -1"]
            shown = ch.code_of(app, "#diff-view") + "".join(ch.diff_rows(app))
            assert "+yz" in shown
            assert not CONTROLS.search(shown)
            assert "52;c" not in shown

    ch.run(scenario)


def test_a_long_diff_shows_five_thousand_lines_and_a_note():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        body = "".join(f"+line {n}\n" for n in range(6000))
        big = f"diff --git a/big.txt b/big.txt\n--- /dev/null\n+++ b/big.txt\n@@ -0,0 +1,6000 @@\n{body}"
        link.get_replies[ch.route_diff(support.GLOBEX, ch.API)] = ch.diff_reply(big)
        async with ch.on_diff(link) as (app, pilot):
            await support.until(lambda: ch.code_of(app, "#diff-view"))
            assert ch.diff_rows(app) == ["big.txt  +6000 -0"]
            assert len(app.query_one("#diff-view", CodeView).lines) == 3000
            assert ch.text_of(app, "#diff-cap") == "Showing the first 3000 of 6004 lines."

    ch.run(scenario)


def test_the_route_helper_builds_the_path_the_fake_link_serves():
    assert route("/diff", support.GLOBEX, repo=ch.API) == ch.route_diff(support.GLOBEX, ch.API)


def test_a_diff_the_checkout_failed_to_give_is_never_shown_as_no_changes():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        asked = ch.route_diff(support.GLOBEX, ch.API)
        link.get_replies[asked] = ch.diff_reply(failed=True)
        async with ch.booted(link) as (app, pilot):
            await ch.open_run(app, pilot, link)
            await pilot.press("d")
            await support.until(lambda: ch.text_of(app, "#diff-note").startswith("This diff could not be read."))
            link.get_replies[asked] = ch.diff_reply(ch.ADD)
            await pilot.press("R")
            await support.until(lambda: ch.diff_rows(app) == ["README.md  +2 -0"])
            assert ch.text_of(app, "#diff-note") == ""

    ch.run(scenario)


def test_an_empty_diff_from_an_old_sidecar_confirms_nothing():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        link.get_replies[ch.route_diff(support.GLOBEX, ch.API)] = ch.diff_reply(reported=False)
        async with ch.booted(link) as (app, pilot):
            await ch.open_run(app, pilot, link)
            await pilot.press("d")
            await support.until(lambda: "cannot confirm there are no changes" in ch.text_of(app, "#diff-note"))

    ch.run(scenario)


def test_untracked_files_are_listed_after_the_changed_ones_and_say_why_they_have_no_diff():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        link.get_replies[ch.route_diff(support.GLOBEX, ch.API)] = ch.diff_reply(untracked=["notes.txt"])
        async with ch.booted(link) as (app, pilot):
            await ch.open_run(app, pilot, link)
            await pilot.press("d")
            await support.until(lambda: ch.diff_rows(app) == ["notes.txt  not tracked by git yet"])
            assert ch.text_of(app, "#diff-note") == "No tracked file has changed in this checkout."
            await support.until(lambda: "notes.txt has no diff" in ch.text_of(app, "#diff-view-note"))

    ch.run(scenario)


BRANCH = {"based": True, "base": "abcdef1234", "base_branch": "main", "base_reason": ""}


@pytest.mark.parametrize(
    ("reply", "said"),
    [
        (BRANCH, "This branch has no change since it started at abcdef1 on main."),
        ({"based": False}, "This view needs a newer sidecar."),
        ({**BRANCH, "base_reason": "default-branch"}, "This checkout is on main, its default branch"),
        ({**BRANCH, "base_reason": "unrelated"}, "This branch shares no history with main."),
        ({**BRANCH, "base_reason": "no-default", "base_branch": ""}, "no default branch to compare with"),
        ({"failed": True}, "This view could not be read."),
    ],
)
def test_the_branch_view_says_where_the_branch_started_or_why_it_cannot(reply: dict, said: str):
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        link.get_replies[ch.route_diff(support.GLOBEX, ch.API) + "&view=branch"] = ch.diff_reply(**reply)
        async with ch.on_diff(link) as (app, pilot):
            await pilot.press("b")
            await support.until(lambda: said in ch.text_of(app, "#diff-note"))
            assert "[Since branch start]" in ch.text_of(app, "#diff-views")
            await pilot.press("b")
            await support.until(lambda: ch.diff_rows(app) == ["src/app.py  +1 -1", "README.md  +2 -0"])

    ch.run(scenario)


def test_the_open_diff_is_read_again_when_the_workspace_changes():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        async with ch.on_diff(link) as (app, pilot):
            link.get_replies[ch.route_diff(support.GLOBEX, ch.API)] = ch.diff_reply(ch.ADD)
            frame = support.detail_frame(support.GLOBEX)
            frame["detail"]["workspace_rev"] = 99
            link.push(frame)
            await support.until(lambda: ch.diff_rows(app) == ["README.md  +2 -0"])

    ch.run(scenario)


def test_a_failed_refresh_keeps_the_diff_and_says_it_is_old():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        async with ch.on_diff(link) as (app, pilot):
            link.get_replies[ch.route_diff(support.GLOBEX, ch.API)] = ch.diff_reply(failed=True)
            await pilot.press("R")
            await support.until(lambda: "The last read failed" in ch.text_of(app, "#diff-note"))
            assert ch.diff_rows(app) == ["src/app.py  +1 -1", "README.md  +2 -0"]

    ch.run(scenario)


def test_a_diff_read_before_the_sidecar_was_lost_stays_and_is_marked_stale():
    async def scenario() -> None:
        link = support.FakeLink()
        ch.serve(link)
        async with ch.on_diff(link) as (app, pilot):
            link.get_replies[ch.route_diff(support.GLOBEX, ch.API)] = ch.diff_reply(served="volume")
            link.push(support.state_frame(sidecars=()))
            await support.until(lambda: "The sidecar stopped answering" in ch.text_of(app, "#diff-read"))
            assert "stale" in ch.text_of(app, "#tabs")
            assert ch.diff_rows(app) == ["src/app.py  +1 -1", "README.md  +2 -0"]

    ch.run(scenario)


def test_a_finished_run_offers_no_diff():
    async def scenario() -> None:
        link = support.FakeLink()
        async with ch.booted(link) as (app, pilot):
            await ch.open_run(app, pilot, link, support.WEBAPP)
            assert "Diff" not in ch.text_of(app, "#tabs")
            await pilot.press("d")
            await support.until(lambda: any("no Diff" in n.message for n in app._notifications))
            assert not any(one.startswith("/diff") for one in link.gets)

    ch.run(scenario)
