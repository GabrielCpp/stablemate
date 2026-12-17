"""Attention events and live feed dispatch must reflect existing conditions, not only the next alert edge."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from litestar import Litestar
from litestar.testing import TestClient

from groom import app as groom_app, projection, state, store
from groom.alerts import Alert
from groom.attention import AttentionEvent
from groom.models import GateInfo, RunTelemetry, WorkflowContainer


@pytest.fixture(autouse=True)
def isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
    monkeypatch.setattr(state, "RUNS", {})
    monkeypatch.setattr(state, "WORKFLOWS", {})
    monkeypatch.setattr(state, "CLIENTS", set())
    monkeypatch.setattr(state, "WATCHING", {})
    monkeypatch.setattr(state, "FEEDS", {})
    monkeypatch.setattr(state, "EVENTS", {})
    store.reset()
    yield
    store.reset()


def test_initial_snapshot_includes_blocked_run_without_fleet_row(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
    monkeypatch.setattr(state, "RUNS", {
        "acme": RunTelemetry(run_id="acme", wait_kind="operator",
                             wait_gate_question="Proceed?", current_node="review"),
    })
    store.reset()
    try:
        snapshot = projection.state_message([])
        assert snapshot["attention"][0]["event"] == "blocked"
        assert snapshot["attention"][0]["question"] == "Proceed?"
    finally:
        store.reset()


@pytest.mark.parametrize("kind", ["machine", "cap", "retry", ""])
def test_expected_waits_do_not_wake_monitor(kind: str) -> None:
    state.RUNS["acme"] = RunTelemetry(run_id="acme", wait_kind=kind)
    assert projection.state_message([])["attention"] == []


def test_legacy_sidecar_gate_uses_run_identity() -> None:
    wf = WorkflowContainer(container_id="container", name="coder", run_id="acme")
    wf.gates["gate.md"] = GateInfo(workflow_id="container", file_path="gate.md", question="Proceed?")
    event = projection.attention_events([wf])[0]
    assert event.run_id == "acme"
    assert event.question == "Proceed?"


def test_websocket_route_sends_existing_conditions() -> None:
    state.RUNS["acme"] = RunTelemetry(run_id="acme", terminal="terminal")
    with TestClient(Litestar(route_handlers=[groom_app.dashboard_ws])) as client:
        with client.websocket_connect("/ws") as socket:
            frame = socket.receive_json()
    assert frame["attention"][0]["run_id"] == "acme"
    assert frame["attention"][0]["event"] == "ended"


def test_alert_dispatch_wakes_feed_before_external_notification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def produce() -> tuple[float, AttentionEvent]:
        queue: asyncio.Queue = asyncio.Queue()
        state.add_feed(queue, "acme")
        state.RUNS["acme"] = RunTelemetry(run_id="acme", current_node="review",
                                          wait_gate_question="Proceed?")

        def push(title: str, message: str) -> None:
            assert not queue.empty(), "the feed subscriber must wake before external push"

        monkeypatch.setattr(groom_app.notify, "push", push)
        try:
            await groom_app._dispatch_alerts([Alert("acme", "BLOCKED", "operator needed")])
            return await queue.get()
        finally:
            state.remove_feed(queue)

    _ts, event = asyncio.run(produce())
    assert event.node == "review"
    assert event.question == "Proceed?"
