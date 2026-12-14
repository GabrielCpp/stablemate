from __future__ import annotations

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from typing import Any

import _pane_support as pane
import _tui_support as support
from textual.pilot import Pilot
from textual.widgets import OptionList

from groom.tui.activity import Timeline, read_timeline
from groom.tui.app import GroomTui
from groom.tui.widgets.activity import ActivityTab

URL = "/api/run/run-running/activity"
PLAN, BUILD, REVIEW = "001-plan", "002-build", "003-review"
CHURN, STEP, FAILED = "churn:1", "step:2", "failed:1"


def row(slug: str, node: str, status: str, started: float, result: str) -> dict[str, Any]:
    live = status == "running"
    return {
        "slug": slug, "node": node, "visit": slug[:3], "work_id": "", "flow": "dev", "pass": 1, "model": "claude",
        "started_ts": started, "ended_ts": None if live else started + 60, "duration_s": None if live else 60.0,
        "cost_usd": None if live else 1.5, "output_tokens": 1500, "cache_read_tokens": 0, "status": status,
        "result": result, "session_id": "", "matched": True,
    }


def entry(kind: str, key: str, ts: float, **fields: Any) -> dict[str, Any]:
    return {"kind": kind, "key": key, "ts": ts, "name": key, "node": key, "duration_s": 2.0, "result": ""} | fields


def steps(ts: float, *keys: str) -> dict[str, Any]:
    made = [entry("step", key, ts + at, name=f"step {key[5:]}") for at, key in enumerate(keys)]
    return {"kind": "steps", "key": f"steps:{keys[0]}", "ts": ts, "steps": made, "count": len(made), "time_s": 4.0}


def part(state: str, *entries: dict[str, Any]) -> dict[str, Any]:
    return {
        "flow": "dev", "pass": 1, "state": state, "time_s": 60.0, "cost_usd": 1.5, "first_ts": 1.0,
        "entries": list(entries),
    }


def item(name: str, outcome: str, live: bool, *passes: dict[str, Any]) -> dict[str, Any]:
    return {
        "work_id": name, "outcome": outcome, "latest": live, "running": live, "time_s": 60.0, "cost_usd": 1.5,
        "passes": list(passes),
    }


def activity(*late: dict[str, Any], **fields: Any) -> dict[str, Any]:
    reply: dict[str, Any] = {
        "run_id": "run-running",
        "rows": [
            row(PLAN, "plan", "done", 100.0, "planned the work"),
            row(BUILD, "build", "failed", 200.0, "could not build"),
            row(REVIEW, "review", "running", 300.0, "reading the change"),
            *(row(one["key"], one["key"][4:], "running", one["ts"], "new work") for one in late),
        ],
        "items": [
            item("first-item", "done", False, part("passed", steps(90.0, "step:1", STEP), {"kind": "turn", "key": PLAN, "ts": 100.0})),
            item(
                "second-item", "uncounted", True,
                part(
                    "running",
                    {"kind": "turn", "key": BUILD, "ts": 200.0},
                    entry("failed", FAILED, 200.0, name="build", result="could not build", problem=True, turn=BUILD),
                    entry("churn", CHURN, 250.0, name="CHURN", result="build repeated 5 times", problem=True),
                    {"kind": "running", "key": REVIEW, "ts": 300.0}, *late,
                ),
            ),
        ],
        "problems": 2, "log_count": 12, "as_of": 400.0, "older": 0, "step_count": 2,
    }
    return reply | fields


def timeline(running: bool = True, **fields: Any) -> Timeline:
    return read_timeline(activity(**fields), running)


def turn(slug: str, *entries: dict[str, Any], **fields: Any) -> dict[str, Any]:
    head = next(one for one in activity()["rows"] if one["slug"] == slug)
    return {
        "run_id": "run-running", "head": head, "entries": list(entries), "cut": False, "prompt": "do the work",
        "thinking": "hmm",
    } | fields


def said(text: str) -> dict[str, Any]:
    return {"kind": "message", "role": "assistant", "text": text, "collapsed": False, "key": f"said:{text}"}


def problem() -> dict[str, Any]:
    return {
        "kind": "churn", "key": CHURN, "happened": "The build ran five times.",
        "head": {"name": "churn", "work_id": "second-item", "flow": "dev", "pass": 1, "started_ts": 250.0, "state": ""},
        "next": {"key": REVIEW, "noun": "turn", "text": "The review turn ran."},
    }


def answer(link: support.FakeLink, reply: dict[str, Any]) -> None:
    for window in ("?items=20", "?skip=0", ""):
        link.get_replies[f"{URL}{window}"] = reply


def serve(link: support.FakeLink, **fields: Any) -> None:
    answer(link, activity(**fields))
    link.get_replies |= {
        f"{URL}/{PLAN}": turn(PLAN, said("planned")),
        f"{URL}/{BUILD}": turn(BUILD, said("tried to build")),
        f"{URL}/{REVIEW}": turn(REVIEW, said("reviewing")),
        "/api/run/run-running/entry/churn%3A1": problem(),
    }


def tab(app: GroomTui) -> ActivityTab:
    return app.screen.query_one(ActivityTab)


def rows(app: GroomTui) -> list[str]:
    listing = tab(app).listing
    return [str(listing.get_option_at_index(at).prompt).strip() for at in range(listing.option_count)]


def text(app: GroomTui, selector: str) -> str:
    return pane.plain(app, selector)


def options(app: GroomTui, selector: str) -> list[str]:
    listing = app.screen.query_one(selector, OptionList)
    return [str(listing.get_option_at_index(at).prompt) for at in range(listing.option_count)]


@asynccontextmanager
async def opened(link: support.FakeLink) -> AsyncIterator[tuple[GroomTui, Pilot]]:
    async with pane.booted(link) as (app, pilot):
        await pane.open_run(app, pilot, link, support.GLOBEX)
        await pilot.press("t")
        await support.until(lambda: tab(app).timeline is not None and tab(app).listing.has_focus)
        yield app, pilot


async def push_rev(app: GroomTui, link: support.FakeLink, rev: int) -> None:
    asked = len(link.gets)
    frame = support.detail_frame(support.GLOBEX)
    frame["detail"]["activity_rev"] = rev
    link.push(frame)
    await support.until(lambda: any(one.startswith(f"{URL}?") for one in link.gets[asked:]))
