from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from _otlp_support import metrics_request
from groom import alerts, otlp, state, store, turn_series

LIVE = {"node": "qa-book", "activity": "qa", "work_id": "w-live"}


@contextmanager
def _telemetry() -> Iterator[None]:
    with tempfile.TemporaryDirectory() as tmp, patch.dict(
        os.environ,
        {"GROOM_DB": str(Path(tmp) / "groom.db"), "GROOM_STALL_MIN": "90", "GROOM_STUCK_MIN": "75"},
    ):
        store.reset()
        state.RUNS.clear()
        try:
            yield
        finally:
            store.reset()
            state.RUNS.clear()


def _point(name: str, value: float, attrs: dict[str, str]) -> list[dict]:
    return otlp.parse_metrics(metrics_request(name, value=value, gauge=True, attrs=attrs))


def _batch(idle_s: float, node_elapsed_s: float = 180 * 60) -> list[dict]:
    points = _point("workhorse.node.active", 1, {"node": "qa-book"})
    points += _point("workhorse.node.elapsed_s", node_elapsed_s, {"node": "qa-book"})
    points += _point("workhorse.turn.active", 1, LIVE)
    points += _point("workhorse.turn.elapsed_s", 3069, LIVE)
    points += _point("workhorse.turn.idle_s", idle_s, LIVE)
    for index in range(3):
        stale = {"node": f"old-{index}", "activity": "x", "work_id": f"w-{index}"}
        points += _point("workhorse.turn.active", 0, stale)
        points += _point("workhorse.turn.elapsed_s", 0.0, stale)
        points += _point("workhorse.turn.idle_s", 0.0, stale)
        points += _point("workhorse.turn.compactions", 0, stale)
    return points


def _ingest(points: list[dict], now: float) -> None:
    alerts.ingest_metrics(turn_series.live_turn_points(points), now=now)


def test_stale_zero_turn_series_do_not_hide_the_live_turn() -> None:
    with _telemetry():
        _ingest(_batch(idle_s=10), now=1000.0)
        run = state.RUNS["run-1"]
        assert run.turn_active is True
        assert run.turn_elapsed_s == 3069
        assert run.turn_idle_s == 10


def test_stale_zero_turn_series_do_not_refire_node_age_stuck_every_batch() -> None:
    with _telemetry():
        for now in (1000.0, 1060.0):
            _ingest(_batch(idle_s=10), now=now)
            assert alerts.check_time_rules(now=now) == []


def test_a_batch_whose_only_turn_active_point_is_zero_still_clears_the_turn() -> None:
    with _telemetry():
        _ingest(_batch(idle_s=10), now=1000.0)
        _ingest(_point("workhorse.turn.active", 0, LIVE), now=1001.0)
        run = state.RUNS["run-1"]
        assert run.turn_active is False
        assert run.turn_elapsed_s == 0.0
        assert run.turn_idle_s == 0.0


def test_a_silent_live_turn_fires_idle_stuck_once_despite_stale_zero_series() -> None:
    with _telemetry():
        _ingest(_batch(idle_s=76 * 60), now=1000.0)
        fired = alerts.check_time_rules(now=1000.0)
        assert [a.rule for a in fired] == ["STUCK"]
        assert "agent turn" in fired[0].message
        _ingest(_batch(idle_s=76 * 60), now=1060.0)
        assert alerts.check_time_rules(now=1060.0) == []
