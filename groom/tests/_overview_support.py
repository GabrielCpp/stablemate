from __future__ import annotations

from typing import Any

import _tui_support as support
from textual.widgets import OptionList

from groom.tui.app import GroomTui
from groom.tui.widgets.overview import OverviewTab

URL = "/api/run/run-running/overview"
FIGURES = {
    "finished": True, "reports_cost": True, "cost_usd": 12.5, "turns": 5, "priced_turns": 4, "active_s": 3600.0,
    "items_done": 2, "items_total": 8, "est_usd": 9.0, "backends": ["claude"], "wall_s": 7200.0, "sessions": 2,
    "conversations": 4,
}


def line(kind: str, name: str, time_s: float, cost: float | None, children: list[dict] | None = None) -> dict:
    return {
        "kind": kind, "name": name, "visits": 2, "time_s": time_s, "turns": 2, "cost_turns": 2, "cost_usd": cost,
        "output_tokens": 1500, "retries": 0, "children": children or [], "title": "",
    }


def node(name: str, time_s: float, cost: float | None, median: float | None) -> dict:
    return {
        **line("agent", name, time_s, cost), "node": name, "samples": 2, "longest_s": time_s,
        "norm": {"median_s": median, "runs": 6},
    }


def overview(**fields: Any) -> dict[str, Any]:
    build = line("state", "build", 2000.0, 8.0, [line("node", "implement", 1500.0, 8.0)])
    reply: dict[str, Any] = {
        "finished": True, "run_id": "run-running", "ending": None, "as_of_ts": None, "compare": None, "norm_runs": 6,
        "cost": {"reports_cost": True, "usd": 12.5},
        "figures": FIGURES,
        "standing": {
            "gates": 1, "gate_wait_s": 60.0, "failed_steps": 1, "retries": 1, "failed_gate_checks": 0,
            "churn_alerts": 0, "problems": 2,
        },
        "flows": [line("flow", "dev", 2000.0, 8.0, [build]), line("flow", "review", 1600.0, 9.0)],
        "nodes": [node("implement", 1500.0, 8.0, 300.0), node("judge", 900.0, None, None)],
        "items": {
            "rows": [
                {"work_id": "first-item", "last_ts": 10.0, "seconds": 900.0, "output_tokens": 10, "passes": 2,
                 "cost_usd": 4.0, "outcome": "done", "flows": [
                     line("flow", "dev", 600.0, 1.0, [line("node", "implement", 600.0, 1.0)]),
                     line("flow", "review", 300.0, 3.0),
                 ]},
                {"work_id": "second-item", "last_ts": 20.0, "seconds": 500.0, "output_tokens": 10, "passes": 1,
                 "cost_usd": 3.0, "outcome": "unknown", "flows": [line("flow", "dev", 500.0, 3.0)]},
            ],
            "outside": {"time_s": 100.0, "cost_usd": 5.5, "output_tokens": 0, "flows": [line("flow", "resolve", 100.0, 5.5)]},
            "total": {"time_s": 1500.0, "cost_usd": 12.5, "output_tokens": 20},
        },
        "time_s": 3600.0,
        "clock": {
            "wall": 7200.0, "agent": 3000.0, "deterministic": 300.0, "infra": 300.0, "wait": 60.0,
            "unclassified": 0.0, "resume_gap": 3540.0,
        },
        "models": [
            {"model": "claude-sonnet", "turns": 5, "cost_turns": 4, "cost_usd": 12.5, "output_tokens": 1_200_000,
             "cache_read_tokens": 3400, "cache_read_share": 0.91},
        ],
        "sessions": [
            {"start_ts": 1.0, "active_s": 60.0, "gap_s": 3540.0,
             "ended": {"terminal": "fail", "cause_words": "the turn timed out", "error_kind": "", "message": ""}},
            {"start_ts": 4000.0, "active_s": 3540.0, "gap_s": None, "ended": None},
        ],
        "facts": {"started_ts": 1.0, "branch": "feature/one", "run_dir": "/srv/runs/one"},
    }
    return reply | fields


def said(app: GroomTui) -> str:
    tab = app.screen.query_one(OverviewTab)
    return "\n".join(
        str(line.text) for widget in tab.query("*") if widget.display and widget.region.height
        for line in widget.render_lines(widget.region.reset_offset) if not widget.children
    )


def rows(app: GroomTui) -> list[str]:
    listing = app.screen.query_one("#overview-breakdown", OptionList)
    return [str(listing.get_option_at_index(at).prompt) for at in range(listing.option_count)]


async def open_overview(app: GroomTui, pilot: Any, link: support.FakeLink) -> None:
    link.push(support.state_frame())
    await support.until(lambda: app.store.runs)
    await app.open_run(support.GLOBEX)
    link.push(support.detail_frame(support.GLOBEX))
    await support.until(lambda: app.pane.tab)
    await pilot.press("o")
