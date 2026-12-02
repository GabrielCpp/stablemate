from __future__ import annotations

from typing import Any

SETTLE_S = 1.0


def retrying(row: dict[str, Any], entries: list[dict[str, Any]] | None) -> dict[str, Any]:
    if not entries or row["status"] not in ("failed", "interrupted") or row["ended_ts"] is None:
        return row
    if max(float(entry["ts"]) for entry in entries) <= row["ended_ts"] + SETTLE_S:
        return row
    return row | {"status": "running", "ended_ts": None}
