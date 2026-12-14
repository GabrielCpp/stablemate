from __future__ import annotations

import time
from typing import Any

import _activity_support as ac
import _overview_support as ov
import _tui_support as support
from _pane_support import booted as booted
from _pane_support import open_run as open_run
from _pane_support import plain as plain
from _pane_support import run as run
from rich.text import Text
from textual.pilot import Pilot
from textual.widgets import Static

from groom.tui.app import GroomTui
from groom.tui.history import HistoryFilters as HistoryFilters
from groom.tui.screens.history import HistoryScreen

URL = "/api/history"
NOW = time.time()
DAY = 86400
ENDINGS = [["success", "success"], ["failed", "failed"]]


def ended(run_id: str, **fields: Any) -> dict:
    return {
        "run_id": run_id, "workflow": "coder", "repo": "acme", "branch": "main", "ready": True, "unreadable": False,
        "archived": False, "indexed": True, "ending": "success", "ending_label": "success", "cause": "",
        "ended_ts": NOW - 3600, "active_s": 600, "wall_s": 1200, "cost_usd": 4.0, "est_usd": None, "priced_turns": 8,
        "turns": 8, "items_done": 2, "items_total": 2, "gates": 0, "problems": 0, "per_item_usd": 2.0,
        "per_item_est_usd": None, "vs_pct": None,
    } | fields


RUNS = [
    ended("run-a"),
    ended("run-b", workflow="author", repo="globex", ending="failed", ending_label="failed", problems=3),
]


def history(*runs: dict, medians: dict | None = None) -> dict:
    return {"runs": list(runs), "medians": medians or {}, "endings": ENDINGS}


def stock(*runs: dict) -> support.FakeLink:
    link = support.FakeLink()
    link.get_replies[URL] = history(*(runs or RUNS))
    for entry in runs or RUNS:
        root = "/api/archive" if entry["archived"] else "/api/run"
        link.get_replies[f"{root}/{entry['run_id']}/overview"] = ov.overview()
        link.get_replies[f"{root}/{entry['run_id']}/activity?items=20"] = ac.activity()
    return link


async def screen_of(app: GroomTui) -> HistoryScreen:
    await support.until(lambda: isinstance(app.screen, HistoryScreen) and app.screen.is_mounted)
    assert isinstance(app.screen, HistoryScreen)
    return app.screen


async def opened(app: GroomTui, pilot: Pilot, rows: int = 2) -> HistoryScreen:
    await pilot.press("H")
    screen = await screen_of(app)
    await support.until(lambda: screen.table.row_count == rows)
    return screen


def ids(screen: HistoryScreen) -> list[str]:
    return [str(row.key.value) for row in screen.table.ordered_rows]


def said(screen: HistoryScreen, selector: str) -> str:
    content = screen.query_one(selector, Static).content
    return content.plain if isinstance(content, Text) else str(content)


def ended_detail(ended: dict) -> dict:
    frame = support.detail_frame(support.GLOBEX)
    frame["detail"]["ended"] = ended
    return frame
