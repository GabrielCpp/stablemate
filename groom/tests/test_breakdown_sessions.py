from __future__ import annotations

from typing import Any

from groom import alerts, flows, projection, state
from groom.models import RunTelemetry, WorkflowContainer, WorkflowState


def _span(
    span_id: str,
    *,
    name: str,
    node: str = "",
    parent_id: str = "",
    start_ts: float = 100.0,
    end_ts: float = 110.0,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "workflow": "coder",
        "trace_id": "t1",
        "span_id": span_id,
        "parent_id": parent_id,
        "name": name,
        "node": node,
        "start_ts": start_ts,
        "end_ts": end_ts,
        "profile_cost_usd": 0.5 if name == "agent_turn" else None,
        "est_cost_usd": None,
        "profile_output_tokens": 100 if name == "agent_turn" else 0,
        "attrs": attrs or {},
    }


def test_flow_tree_collects_distinct_session_ids_in_visit_order_and_leaves_non_agent_blank():
    spans = [
        _span("fl", name="builder", node="builder", start_ts=1.0, end_ts=90.0, attrs={"workhorse.depth": 0}),
        _span("st", name="work", node="work", parent_id="fl", start_ts=2.0, end_ts=85.0, attrs={"workhorse.span_kind": "state", "workhorse.depth": 1}),
        _span("n1", name="implement", node="implement", parent_id="st", start_ts=5.0, end_ts=25.0),
        _span("n2", name="implement", node="implement", parent_id="st", start_ts=30.0, end_ts=50.0),
        _span("n3", name="implement", node="implement", parent_id="st", start_ts=55.0, end_ts=70.0),
        _span("t2", name="agent_turn", node="implement", parent_id="n2", start_ts=31.0, end_ts=49.0, attrs={"session.id": "ses_first"}),
        _span("t3", name="agent_turn", node="implement", parent_id="n3", start_ts=56.0, end_ts=69.0, attrs={"session.id": "ses_second"}),
        _span("t1", name="agent_turn", node="implement", parent_id="n1", start_ts=6.0, end_ts=24.0, attrs={"session.id": "ses_first"}),
        _span("t4", name="agent_turn", node="implement", parent_id="n3", start_ts=69.5, end_ts=70.0, attrs={"session.id": "  "}),
        _span("chk", name="checks", node="checks", parent_id="st", start_ts=72.0, end_ts=80.0),
    ]
    rows = flows.build_flows(spans)
    work_state = rows[0]["children"][0]
    by_name = {child["name"]: child for child in work_state["children"]}
    assert by_name["implement"]["session_ids"] == ["ses_first", "ses_second"]
    assert by_name["checks"]["session_ids"] == []
    assert "session_ids" not in work_state


def test_ingest_metrics_tracks_work_id_and_turn_session_id_and_clears_when_idle():
    state.RUNS.clear()
    try:
        alerts.ingest_metrics(
            [
                {
                    "run_id": "run-live",
                    "name": "workhorse.node.active",
                    "value": 1,
                    "ts": 100.0,
                    "level": True,
                    "attrs": {"node": "implement", "flow": "builder", "state": "work", "work_id": "SM-1"},
                },
                {
                    "run_id": "run-live",
                    "name": "workhorse.turn.active",
                    "value": 1,
                    "ts": 100.0,
                    "level": True,
                    "attrs": {"node": "implement", "work_id": "SM-1", "session_id": "ses_live_abc"},
                },
            ],
            now=100.0,
        )
        tel = state.RUNS["run-live"]
        assert tel.current_work_id == "SM-1"
        assert tel.turn_session_id == "ses_live_abc"

        alerts.ingest_metrics(
            [
                {
                    "run_id": "run-live",
                    "name": "workhorse.turn.active",
                    "value": 0,
                    "ts": 110.0,
                    "level": True,
                    "attrs": {"node": ""},
                },
                {
                    "run_id": "run-live",
                    "name": "workhorse.node.active",
                    "value": 0,
                    "ts": 110.0,
                    "level": True,
                    "attrs": {"node": ""},
                },
            ],
            now=110.0,
        )
        assert tel.current_work_id == ""
        assert tel.turn_session_id == ""
    finally:
        state.RUNS.clear()


def test_running_node_exposes_work_id_and_session_id_only_during_agent_turn():
    wf = WorkflowContainer(
        container_id="c1",
        name="run-1",
        workflow_type="coder",
        state=WorkflowState.RUNNING,
        run_id="run-1",
    )
    agent_tel = RunTelemetry(
        run_id="run-1",
        current_node="implement",
        current_flow="builder",
        current_state="work",
        current_work_id="SM-1",
        turn_active=True,
        turn_session_id="ses_live_999",
        node_elapsed_s=12.0,
        last_beat_ts=1000.0,
    )
    running = projection.running_node(wf, agent_tel, now=1000.0)
    assert running is not None
    assert running["work_id"] == "SM-1"
    assert running["session_id"] == "ses_live_999"

    step_tel = RunTelemetry(
        run_id="run-1",
        current_node="checks",
        current_flow="builder",
        current_state="work",
        current_work_id="SM-1",
        turn_active=False,
        turn_session_id="ses_stale",
        node_elapsed_s=4.0,
        last_beat_ts=1000.0,
    )
    step_running = projection.running_node(wf, step_tel, now=1000.0)
    assert step_running is not None
    assert step_running["work_id"] == "SM-1"
    assert step_running["session_id"] == ""
