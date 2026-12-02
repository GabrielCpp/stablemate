from __future__ import annotations

from typing import Any

TURN_GAUGES = (
    "workhorse.turn.active",
    "workhorse.turn.elapsed_s",
    "workhorse.turn.idle_s",
    "workhorse.turn.compactions",
)


def live_turn_points(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    live: dict[str, dict[str, Any]] = {}
    for point in points:
        run_id = point.get("run_id") or ""
        if run_id and point.get("name") == "workhorse.turn.active" and float(point.get("value") or 0.0) >= 1:
            live.setdefault(run_id, point.get("attrs") or {})
    return [
        point
        for point in points
        if point.get("name") not in TURN_GAUGES
        or (point.get("run_id") or "") not in live
        or (point.get("attrs") or {}) == live[point.get("run_id") or ""]
    ]
