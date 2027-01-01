from __future__ import annotations

import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from _store_lock import lock_held

from groom import live, state, store
from groom.models import LIVENESS_METRICS
from groom.store import work


@pytest.fixture(autouse=True)
def isolated_groom(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    monkeypatch.setenv("GROOM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
    monkeypatch.setenv("GROOM_FLUSH_S", "0.01")
    store.reset()
    live.reset()
    state.clear_runs()
    state.CLIENTS.clear()
    state.FEEDS.clear()
    state.SCANNING = False
    yield
    state.clear_runs()
    state.CLIENTS.clear()
    state.FEEDS.clear()
    live.reset()
    store.reset()


def _agent_turn(span_id: str, run_id: str, story: str, at: float) -> dict[str, Any]:
    checkouts = json.dumps([
        {
            "role": "cwd",
            "origin": "https://example.com/acme/api-service.git",
            "root": "/w/api-service",
        }
    ])
    return {
        "span_id": span_id,
        "trace_id": "aa" * 16,
        "parent_id": "",
        "run_id": run_id,
        "workflow": "coder",
        "repo": "",
        "branch": "main",
        "node": "dev",
        "name": "agent_turn",
        "run_dir": f"/w/api-service/.agents/runs/coder-{run_id}",
        "start_ts": at,
        "end_ts": at + 60.0,
        "status": "ok",
        "attrs": {
            "backend": "claude",
            "session.id": f"session-{run_id}",
            "total_cost_usd": 1.0,
            "usage.output_tokens": 10,
            "duration_ms": 60_000,
            "workhorse.repositories.start": checkouts,
            f"{work.MARK}story": story,
        },
        "resume_generation": 1,
    }


def test_clear_runs_resets_turn_work_cursor() -> None:
    now = time.time()
    store.insert_spans([_agent_turn("sp-old", "run-old", "S1", now - 10.0)])
    assert work.catch_up() == 1
    assert work.work_spend(work.Unit("story", "S1")).total.turns == 1

    store.clear_runs()

    store.insert_spans([_agent_turn("sp-new", "run-new", "S2", now)])
    assert work.catch_up() == 1
    assert work.work_spend(work.Unit("story", "S2")).total.turns == 1


def test_clear_runs_drops_pending_heartbeats() -> None:
    beat_metric = LIVENESS_METRICS[0]
    with lock_held():
        store.insert_metrics([
            {"run_id": "run-old", "name": beat_metric, "ts": 10.0, "value": 1.0}
        ])

    store.clear_runs()

    store.insert_metrics([
        {"run_id": "run-new", "name": beat_metric, "ts": 20.0, "value": 1.0}
    ])

    assert store.run_beat("run-old") == 0.0
