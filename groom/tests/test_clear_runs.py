from __future__ import annotations

import asyncio
import time

import pytest
from litestar.testing import TestClient

from groom import app as groom_app
from groom import live, state, store
from groom.models import RunTelemetry


@pytest.fixture(autouse=True)
def isolated_groom(monkeypatch, tmp_path):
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


def test_store_clear_runs_empties_tables_and_is_idempotent():
    now = time.time()
    store.insert_spans(
        [
            {
                "span_id": "sp1",
                "trace_id": "tr1",
                "parent_span_id": "",
                "run_id": "run-1",
                "workflow": "wf",
                "repo": "acme",
                "branch": "main",
                "run_dir": "",
                "name": "run:wf",
                "start_ts": now - 5,
                "end_ts": now,
                "duration_ms": 5000.0,
                "status": "OK",
                "attrs_json": "{}",
            }
        ]
    )
    assert store.has_run_rows("run-1")

    removed = store.clear_runs()
    assert removed >= 1
    assert not store.has_run_rows("run-1")
    assert store.recent_runs() == []
    assert store.clear_runs() == 0


def test_clear_runs_empties_store_and_live_state():
    now = time.time()
    store.insert_spans(
        [
            {
                "span_id": "sp2",
                "trace_id": "tr2",
                "parent_span_id": "",
                "run_id": "run-live",
                "workflow": "wf",
                "repo": "acme",
                "branch": "main",
                "run_dir": "",
                "name": "run:wf",
                "start_ts": now - 2,
                "end_ts": now,
                "duration_ms": 2000.0,
                "status": "OK",
                "attrs_json": "{}",
            }
        ]
    )

    with TestClient(app=groom_app.create_app()) as client:
        pushed = client.post(
            "/push/progress",
            json={
                "container_id": "c-live-001",
                "run_id": "run-live",
                "name": "live-run",
                "workflow": "wf",
                "repo_name": "acme",
                "current_node": "plan",
            },
        )
        assert pushed.status_code == 201
        state.RUNS["run-live"] = RunTelemetry(run_id="run-live", workflow="wf")

        queue: asyncio.Queue = state.new_client_queue()
        state.add_client(queue)
        snapshot = live.snapshot()
        assert any(row["id"] == "c-live-001" for row in snapshot["runs"])

        cleared = client.delete("/api/runs")
        assert cleared.status_code == 200
        body = cleared.json()
        assert body["ok"] is True
        assert body["cleared"] >= 1

        assert state.WORKFLOWS == {}
        assert state.RUNS == {}
        assert state.EVENTS == {}
        assert state.HISTORIES == {}
        assert not store.has_run_rows("run-live")

        frames = []
        while not queue.empty():
            frames.append(queue.get_nowait())
        assert any(
            frame.get("type") == "run_removed" and frame.get("id") == "c-live-001"
            for frame in frames
        )

        after = client.get("/api/state")
        assert after.status_code == 200
        assert after.json()["runs"] == []

        hist = client.get("/api/history")
        assert hist.status_code == 200
        assert hist.json()["runs"] == []


def test_clear_runs_recovers_after_malformed_push():
    with TestClient(app=groom_app.create_app()) as client:
        pushed = client.post(
            "/push/progress",
            json={
                "container_id": "c-bad-001",
                "name": 123,
                "repo_name": 456,
            },
        )
        assert pushed.status_code == 201

        cleared = client.delete("/api/runs")
        assert cleared.status_code == 200
        assert cleared.json()["ok"] is True

        state_resp = client.get("/api/state")
        assert state_resp.status_code == 200
        assert state_resp.json()["runs"] == []
