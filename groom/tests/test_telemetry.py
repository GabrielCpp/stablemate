"""Tests for groom's collector role: OTLP decode (groom.otlp), the SQLite store (groom.store), the alert rules (groom.alerts), AFK push (groom.notify), and the /v1/traces + /v1/metrics receivers wired through the app."""
from __future__ import annotations

import asyncio
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from litestar.testing import TestClient
from opentelemetry.proto.trace.v1.trace_pb2 import Status

from _otlp_support import metrics_request
from groom import alerts, cli, discovery, notify, otlp, projection, state, status, store
from groom import app as groom_app
from groom.cli import _format_status
from groom.models import LIVENESS_METRICS, WorkflowContainer
from groom.otlp import (
    ExportLogsServiceRequest,
    ExportTraceServiceRequest,
)

_SPAN_IDS = iter(f"{i:016x}" for i in range(1, 10_000))


def _trace_request(specs: list[dict], resource: dict | None = None) -> bytes:
    request = ExportTraceServiceRequest()
    resource_spans = request.resource_spans.add()
    for key, value in (resource or {"run_id": "run-1", "workflow": "coder"}).items():
        kv = resource_spans.resource.attributes.add()
        kv.key, kv.value.string_value = key, value
    scope_spans = resource_spans.scope_spans.add()
    for spec in specs:
        span = scope_spans.spans.add()
        span.trace_id = bytes.fromhex(spec.get("trace_id", "aa" * 16))
        span.span_id = bytes.fromhex(spec.get("span_id") or next(_SPAN_IDS))
        span.name = spec["name"]
        span.start_time_unix_nano = int(spec.get("start", 1000.0) * 1e9)
        span.end_time_unix_nano = int(spec.get("end", 1001.0) * 1e9)
        if spec.get("node"):
            kv = span.attributes.add()
            kv.key, kv.value.string_value = "workhorse.node", spec["node"]
        if spec.get("seq") is not None:
            kv = span.attributes.add()
            kv.key, kv.value.int_value = "workhorse.seq", spec["seq"]
        for key, value in (spec.get("labels") or {}).items():
            kv = span.attributes.add()
            kv.key, kv.value.string_value = key, value
        for key, value in (spec.get("numbers") or {}).items():
            kv = span.attributes.add()
            kv.key = key
            if isinstance(value, float):
                kv.value.double_value = value
            else:
                kv.value.int_value = value
        if spec.get("cut"):
            kv = span.attributes.add()
            kv.key, kv.value.string_value = "workhorse.cut", spec["cut"]
        for name in spec.get("events", []):
            span.events.add().name = name
        if spec.get("error"):
            span.status.code = Status.StatusCode.STATUS_CODE_ERROR
        if spec.get("terminal"):
            kv = span.attributes.add()
            kv.key, kv.value.string_value = "workhorse.terminal", spec["terminal"]
    return request.SerializeToString()


def _logs_request(
    records: list[dict],
    resource: dict | None = None,
) -> bytes:
    """One ExportLogsServiceRequest."""
    request = ExportLogsServiceRequest()
    resource_logs = request.resource_logs.add()
    for key, value in (
        resource or {"run_id": "run-1", "workflow": "okf-builder", "run_dir": "/runs/r1"}
    ).items():
        kv = resource_logs.resource.attributes.add()
        kv.key, kv.value.string_value = key, value
    scope_logs = resource_logs.scope_logs.add()
    for spec in records:
        record = scope_logs.log_records.add()
        record.body.string_value = spec.get("body", "hello")
        record.severity_number = spec.get("severity", 9)
        record.severity_text = spec.get("severity_text", "")
        record.time_unix_nano = int(spec.get("ts", 1000.0) * 1e9)
        for key, value in (spec.get("attrs") or {}).items():
            kv = record.attributes.add()
            kv.key, kv.value.string_value = key, value
    return request.SerializeToString()


class _TelemetryEnv:
    """Fresh GROOM_DB temp file + cleared hot cache around each test."""

    def __enter__(self):
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["GROOM_DB"] = str(Path(self._tmp.name) / "groom.db")
        store.reset()
        state.RUNS.clear()
        return self

    def __exit__(self, *exc):
        store.reset()
        state.RUNS.clear()
        os.environ.pop("GROOM_DB", None)
        self._tmp.cleanup()


def _hermetic_client() -> TestClient:
    with patch.object(discovery, "scan", return_value=[]), \
         patch.object(discovery, "present_container_ids", return_value=None):
        client = TestClient(app=groom_app.create_app())
        client.__enter__()
    return client


def test_parse_traces_extracts_identity_node_and_events():
    body = _trace_request(
        [{"name": "plan", "node": "plan", "start": 10.0, "end": 12.5, "events": ["cap_wait"]}]
    )
    spans = otlp.parse_traces(body)
    assert len(spans) == 1
    span = spans[0]
    assert span["run_id"] == "run-1" and span["workflow"] == "coder"
    assert span["node"] == "plan" and span["status"] == "UNSET"
    assert span["end_ts"] - span["start_ts"] == 2.5
    assert span["attrs"]["events"][0]["name"] == "cap_wait"


def test_store_roundtrip_and_query_filters():
    with _TelemetryEnv():
        store.insert_spans(
            otlp.parse_traces(
                _trace_request(
                    [
                        {"name": "plan", "node": "plan", "start": 10, "end": 11},
                        {"name": "build", "node": "build", "start": 20, "end": 80, "error": True},
                    ]
                )
            )
        )
        assert len(store.query_spans()) == 2
        assert store.query_spans(node="plan")[0]["name"] == "plan"
        assert store.query_spans(status="error")[0]["node"] == "build"
        assert [s["node"] for s in store.query_spans(slower_than=30)] == ["build"]
        assert store.query_spans(run="other-run") == []
        existing_id = store.query_spans(node="plan")[0]["span_id"]
        store.insert_spans(
            otlp.parse_traces(
                _trace_request(
                    [{"name": "plan", "node": "plan", "span_id": existing_id, "start": 10, "end": 11}]
                )
            )
        )
        assert len(store.query_spans(node="plan")) == 1


_TURN = {
    "duration_ms": 230746,
    "total_cost_usd": 1.3442182,
    "usage.input_tokens": 62,
    "usage.output_tokens": 17550,
    "usage.cache_read_input_tokens": 2478104,
    "usage.cache_creation_input_tokens": 55369,
}


def _columns(span_id: str = "") -> dict:
    names = "span_id, duration_ms, total_cost_usd, input_tokens, output_tokens"
    names += ", cache_read_tokens, cache_creation_tokens, pid, resume_generation"
    rows = store._connection().execute(f"SELECT {names} FROM spans ORDER BY span_id")  # noqa: S608
    return {row["span_id"]: dict(row) for row in rows}


def test_usage_and_cost_land_in_promoted_columns_not_only_attrs_json():
    with _TelemetryEnv():
        store.insert_spans(
            otlp.parse_traces(
                _trace_request(
                    [
                        {"name": "agent_turn", "node": "plan-qa", "span_id": "a" * 16,
                         "numbers": _TURN},
                        {"name": "assess", "node": "assess", "span_id": "b" * 16},
                    ],
                    resource={
                        "run_id": "run-1",
                        "workflow": "coder",
                        "process.pid": "4242",
                        "workhorse.resume_generation": "2",
                    },
                )
            )
        )
        turn = _columns()["a" * 16]
        assert turn["duration_ms"] == 230746
        assert turn["total_cost_usd"] == 1.3442182
        assert turn["input_tokens"] == 62 and turn["output_tokens"] == 17550
        assert turn["cache_read_tokens"] == 2478104
        assert turn["cache_creation_tokens"] == 55369
        assert turn["pid"] == 4242
        assert turn["resume_generation"] == 2

        node = _columns()["b" * 16]
        assert node["total_cost_usd"] is None and node["output_tokens"] is None
        assert node["duration_ms"] is None

        conn = store._connection()
        quoted = "SELECT json_extract(attrs_json, '$.\"usage.output_tokens\"') FROM spans"
        row = conn.execute(f"{quoted} WHERE span_id = ?", ("a" * 16,)).fetchone()
        assert row[0] == 17550
        unquoted = "SELECT json_extract(attrs_json, '$.usage.output_tokens') FROM spans"
        assert conn.execute(f"{unquoted} WHERE span_id = ?", ("a" * 16,)).fetchone()[0] is None


def test_repository_snapshots_land_in_span_columns_and_remain_in_attrs():
    repositories = json.dumps(
        [
            {
                "path": "/workspace/docs",
                "role": "cwd",
                "vcs": "unversioned",
                "root": "",
                "origin": "",
                "branch": "",
                "head": "",
            },
            {
                "path": "/workspace/api-service",
                "role": "add_dir",
                "vcs": "git",
                "root": "/workspace/api-service",
                "origin": "git@example.com:api-service.git",
                "branch": "ostler-stories",
                "head": "a" * 40,
            },
        ]
    )
    attrs = {
        "workspace.path.start": "/workspace/api-service",
        "workspace.path.end": "/workspace/api-service",
        "workspace.vcs.start": "git",
        "workspace.vcs.end": "git",
        "git.origin.start": "git@example.com:api-service.git",
        "git.origin.end": "git@example.com:api-service.git",
        "git.branch.start": "ostler-stories",
        "git.branch.end": "main",
        "git.head.start": "a" * 40,
        "git.head.end": "b" * 40,
        "workhorse.repositories.start": repositories,
        "workhorse.repositories.end": repositories,
    }
    with _TelemetryEnv():
        store.insert_spans(
            otlp.parse_traces(
                _trace_request([{"name": "agent_turn", "node": "repair", "labels": attrs}])
            )
        )

        span = store.query_spans()[0]
        assert span["workspace_start"] == "/workspace/api-service"
        assert span["vcs_start"] == "git"
        assert span["origin_start"] == "git@example.com:api-service.git"
        assert span["branch_start"] == "ostler-stories"
        assert span["branch_end"] == "main"
        assert span["head_start"] == "a" * 40
        assert span["head_end"] == "b" * 40
        assert span["repositories_start"] == repositories
        assert json.loads(span["attrs_json"])["git.origin.start"] == attrs["git.origin.start"]


def test_an_output_stamp_on_a_node_span_is_kept_in_attrs_json():
    with _TelemetryEnv():
        store.insert_spans(
            otlp.parse_traces(
                _trace_request(
                    [
                        {
                            "name": "run_qa_plan",
                            "node": "run_qa_plan",
                            "seq": 3,
                            "labels": {"workhorse.out.status": "fail"},
                            "numbers": {"workhorse.out.findings.len": 4},
                        }
                    ]
                )
            )
        )

        attrs = json.loads(store.query_spans()[0]["attrs_json"])
        assert attrs["workhorse.out.status"] == "fail"
        assert attrs["workhorse.out.findings.len"] == 4


def test_promoted_columns_are_added_to_a_database_that_predates_them():
    with _TelemetryEnv():
        legacy = sqlite3.connect(store.db_path())
        legacy.execute(
            "CREATE TABLE spans (span_id TEXT PRIMARY KEY, trace_id TEXT NOT NULL,"
            " parent_id TEXT NOT NULL DEFAULT '', run_id TEXT NOT NULL DEFAULT '',"
            " workflow TEXT NOT NULL DEFAULT '', repo TEXT NOT NULL DEFAULT '',"
            " branch TEXT NOT NULL DEFAULT '', node TEXT NOT NULL DEFAULT '',"
            " name TEXT NOT NULL DEFAULT '', start_ts REAL NOT NULL, end_ts REAL NOT NULL,"
            " status TEXT NOT NULL DEFAULT 'UNSET', attrs_json TEXT NOT NULL DEFAULT '{}')"
        )
        legacy.execute(
            "INSERT INTO spans (span_id, trace_id, start_ts, end_ts) VALUES ('old', 't', 1, 2)"
        )
        legacy.commit()
        legacy.close()

        store.insert_spans(
            otlp.parse_traces(
                _trace_request(
                    [{"name": "agent_turn", "node": "plan-qa", "span_id": "c" * 16,
                      "numbers": _TURN}]
                )
            )
        )
        rows = _columns()
        assert rows["c" * 16]["output_tokens"] == 17550
        assert rows["old"]["output_tokens"] is None


def test_a_table_registered_after_the_store_opened_lands_on_the_open_connection():
    with _TelemetryEnv():
        conn = store._connection()
        store.register_table(
            "late_ledger",
            "CREATE TABLE IF NOT EXISTS late_ledger (item_id TEXT PRIMARY KEY);",
            (("note", "TEXT NOT NULL DEFAULT ''"),),
        )
        try:
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(late_ledger)")}
            assert columns == {"item_id", "note"}
        finally:
            store._TABLES.pop("late_ledger")


def _turn(
    node: str, work_id: str, cost: float, span_id: str, start: float = 1000.0
) -> dict:
    return {
        "name": "agent_turn", "node": node, "span_id": span_id, "start": start,
        "labels": {"work_id": work_id},
        "numbers": {"total_cost_usd": cost, "duration_ms": 60000},
    }


def test_node_costs_totals_agent_spend_and_exposes_the_rework_ratio():
    with _TelemetryEnv():
        store.insert_spans(
            otlp.parse_traces(
                _trace_request(
                    [
                        _turn("plan-qa", "story-a", 2.0, "01" * 8),
                        _turn("plan-qa", "story-a", 2.0, "02" * 8),
                        _turn("plan-qa", "story-b", 2.0, "03" * 8),
                        _turn("implement-plan", "story-a", 1.0, "04" * 8),
                        _turn("implement-plan", "story-b", 1.0, "05" * 8),
                        {"name": "qa", "node": "qa", "span_id": "06" * 8},
                    ]
                )
            )
        )
        rows = {row["node"]: row for row in store.node_costs()}
        assert set(rows) == {"plan-qa", "implement-plan"}

        assert rows["plan-qa"]["turns"] == 3
        assert rows["plan-qa"]["cost_usd"] == 6.0
        assert rows["plan-qa"]["minutes"] == 3.0
        assert rows["plan-qa"]["turns_per_work_id"] == 1.5
        assert rows["implement-plan"]["turns_per_work_id"] == 1.0
        assert rows["plan-qa"]["share"] == 0.75
        assert rows["implement-plan"]["share"] == 0.25


def _failed(node: str, work_id: str, span_id: str, kind: str, start: float) -> dict:
    turn = _turn(node, work_id, 0.0, span_id, start=start)
    turn["labels"]["error.kind"] = kind
    return turn


def test_a_turn_that_ended_on_an_error_is_a_retry_and_no_lap():
    with _TelemetryEnv():
        store.insert_spans(
            otlp.parse_traces(
                _trace_request(
                    [
                        _failed("review", "story-a", "21" * 8, "cap", 1000.0),
                        _failed("review", "story-a", "22" * 8, "cap", 1010.0),
                        _turn("review", "story-a", 1.0, "23" * 8, start=1020.0),
                        _failed("review", "story-a", "24" * 8, "timeout", 1030.0),
                        _turn("review", "story-a", 2.0, "25" * 8, start=1040.0),
                        _turn("review", "story-b", 1.0, "26" * 8, start=1050.0),
                        _failed("write", "story-a", "27" * 8, "cap", 1060.0),
                    ]
                )
            )
        )

        rows = {row["node"]: row for row in store.loop_convergence(min_work_items=1)}

        assert set(rows) == {"review"}
        assert (rows["review"]["turns"], rows["review"]["retries"]) == (3, 3)
        assert (rows["review"]["max_laps"], rows["review"]["excess_turns"]) == (2, 1)
        assert rows["review"]["excess_cost_usd"] == 2.0


def test_loop_convergence_reports_the_shape_of_a_lap_distribution():
    """The mean cannot tell "every story took two passes" from "one story took five", and those want different fixes."""
    with _TelemetryEnv():
        store.insert_spans(
            otlp.parse_traces(
                _trace_request(
                    [
                        _turn("plan-qa", "story-a", 1.0, "11" * 8, start=1000.0),
                        _turn("plan-qa", "story-a", 2.0, "12" * 8, start=1010.0),
                        _turn("plan-qa", "story-a", 4.0, "13" * 8, start=1020.0),
                        _turn("plan-qa", "story-b", 1.0, "14" * 8, start=1030.0),
                        _turn("plan-qa", "story-b", 8.0, "15" * 8, start=1040.0),
                        _turn("plan-qa", "story-c", 1.0, "16" * 8, start=1050.0),
                        _turn("implement-plan", "story-a", 5.0, "17" * 8),
                        _turn("implement-plan", "story-b", 5.0, "18" * 8),
                        _turn("implement-plan", "story-c", 5.0, "19" * 8),
                        {"name": "agent_turn", "node": "plan-qa", "span_id": "1a" * 8},
                        {"name": "qa", "node": "qa", "span_id": "1b" * 8},
                    ]
                )
            )
        )
        rows = {row["node"]: row for row in store.loop_convergence()}
        assert set(rows) == {"plan-qa", "implement-plan"}

        churning = rows["plan-qa"]
        assert (churning["work_items"], churning["turns"]) == (3, 6)
        assert churning["exit_rate"] == 0.5
        assert churning["mean_laps"] == 2.0
        assert (churning["median_laps"], churning["max_laps"]) == (2, 3)
        assert churning["at_max"] == 1
        assert churning["share_ge3"] == 1 / 3
        assert churning["cost_usd"] == 17.0
        assert churning["excess_cost_usd"] == 14.0
        assert churning["excess_turns"] == 3
        assert churning["verdict"] == "loose"

        converged = rows["implement-plan"]
        assert converged["exit_rate"] == 1.0
        assert converged["excess_turns"] == 0
        assert converged["excess_cost_usd"] is None
        assert converged["verdict"] == "converged"

        assert [row["node"] for row in store.loop_convergence()] == [
            "plan-qa", "implement-plan"
        ]


def test_loop_convergence_can_be_bounded_away_from_an_earlier_run_of_the_same_id():
    """A benchmark harness replays the same trial under the same run id every round, and the store keeps every round forever."""
    with _TelemetryEnv():
        store.insert_spans(
            otlp.parse_traces(
                _trace_request(
                    [
                        _turn("plan-qa", "story-a", 2.0, "51" * 8, start=1000.0),
                        _turn("plan-qa", "story-a", 3.0, "52" * 8, start=1010.0),
                        _turn("plan-qa", "story-a", 1.0, "53" * 8, start=9000.0),
                    ]
                )
            )
        )
        pooled = store.loop_convergence(min_work_items=1)[0]
        assert (pooled["turns"], pooled["cost_usd"]) == (3, 6.0)

        today = store.loop_convergence(min_work_items=1, since_ts=8000.0)[0]
        assert (today["turns"], today["cost_usd"]) == (1, 1.0)
        assert today["excess_turns"] == 0

        assert len(store.query_spans(since_ts=8000.0)) == 1


def test_loop_convergence_counts_the_turns_whose_cost_cannot_be_trusted():
    """A thrashing node under subscription auth reports $0 of excess and would sort to the bottom of a money-ranked report."""
    with _TelemetryEnv():
        free = {
            "name": "agent_turn", "node": "audit-story", "span_id": "31" * 8,
            "labels": {"work_id": "story-a"},
            "numbers": {"total_cost_usd": 0.0, "usage.output_tokens": 900},
        }
        silent = {
            "name": "agent_turn", "node": "audit-story", "span_id": "32" * 8,
            "labels": {"work_id": "story-b"}, "numbers": {"usage.output_tokens": 900},
        }
        store.insert_spans(
            otlp.parse_traces(
                _trace_request([free, silent, _turn("audit-story", "story-c", 3.0, "33" * 8)])
            )
        )
        row = store.loop_convergence()[0]
        assert (row["turns"], row["priced_turns"]) == (3, 2)
        assert row["zero_cost_turns"] == 1


def test_loop_convergence_reports_the_rate_card_beside_the_bill():
    """The recovery for a `$0` backend: the tokens are reported even when the money is not, so the estimate is what makes such a loop rankable at all."""
    with _TelemetryEnv():
        priced = {
            "name": "agent_turn", "node": "plan-qa", "span_id": "41" * 8,
            "labels": {"work_id": "story-a", "model": "claude-sonnet-5"},
            "numbers": {"total_cost_usd": 0.0, "usage.output_tokens": 1_000_000},
        }
        lap_two = {
            "name": "agent_turn", "node": "plan-qa", "span_id": "42" * 8,
            "labels": {"work_id": "story-a", "model": "claude-sonnet-5"},
            "numbers": {"total_cost_usd": 0.0, "usage.output_tokens": 2_000_000},
        }
        store.insert_spans(otlp.parse_traces(_trace_request([priced, lap_two])))
        row = store.loop_convergence(min_work_items=1)[0]
        assert (row["cost_usd"], row["est_cost_usd"]) == (0.0, 30.0)
        assert (row["est_turns"], row["excess_est_cost_usd"]) == (2, 20.0)


def test_loop_convergence_keys_work_items_by_run_so_slugs_may_repeat():
    """Every coder run has a `story-a`."""
    with _TelemetryEnv():
        for index, run_id in enumerate(("run-a", "run-b", "run-c")):
            store.insert_spans(
                otlp.parse_traces(
                    _trace_request(
                        [_turn("plan-qa", "story-a", 1.0, f"2{index}" * 8)],
                        resource={"run_id": run_id, "workflow": "coder"},
                    )
                )
            )
        rows = {row["node"]: row for row in store.loop_convergence(min_work_items=3)}
        assert rows["plan-qa"]["work_items"] == 3
        assert rows["plan-qa"]["exit_rate"] == 1.0

        assert store.loop_convergence(run="run-a", min_work_items=3) == []
        assert store.loop_convergence(workflow="author", min_work_items=1) == []
        assert len(store.loop_convergence(run="run-a", min_work_items=1)) == 1


def _session_turn(
    node: str, reported: float, start: float, session: str, backend: str = "claude"
) -> dict:
    return {
        "name": "agent_turn", "node": node, "start": start, "end": start + 1.0,
        "labels": {"work_id": "story-a", "backend": backend, "session.id": session},
        "numbers": {"total_cost_usd": reported},
    }


def test_a_resumed_claude_session_charges_each_turn_its_own_share():
    with _TelemetryEnv():
        store.insert_spans(
            otlp.parse_traces(
                _trace_request(
                    [
                        _session_turn("dev-follow-up", 13.0, 1040.0, "s-1"),
                        _session_turn("dev-plan", 2.0, 1000.0, "s-1"),
                        _session_turn("dev-build", 5.0, 1010.0, "s-1"),
                        _session_turn("dev-review", 10.0, 1020.0, "s-1"),
                        _session_turn("dev-follow-up", 12.0, 1030.0, "s-1"),
                        _session_turn("dev-plan", 3.0, 1050.0, "s-2"),
                        _session_turn("dev-build", 1.0, 1060.0, "s-2"),
                        _session_turn("dev-build", 1.5, 1070.0, "s-3", backend="opencode"),
                    ]
                )
            )
        )
        rows = {row["node"]: row["cost_usd"] for row in store.node_costs(run="run-1")}
        assert rows == {
            "dev-plan": 5.0, "dev-build": 5.5, "dev-review": 5.0, "dev-follow-up": 3.0,
        }

        laps = {row["node"]: row for row in store.loop_convergence(min_work_items=1)}
        assert laps["dev-follow-up"]["cost_usd"] == 3.0
        assert laps["dev-follow-up"]["excess_cost_usd"] == 1.0

        profile = store.run_profile("run-1")
        assert profile is not None
        assert profile["work"]["cost_usd"] == 18.5


def test_node_costs_reports_how_many_turns_actually_priced_themselves():
    """codex reports no money under subscription auth, so a mixed run's `share` is a fraction of only the turns that priced themselves."""
    with _TelemetryEnv():
        paid = _turn("plan-qa", "story-a", 4.0, "08" * 8)
        free = {
            "name": "agent_turn", "node": "implement-plan", "span_id": "09" * 8,
            "labels": {"work_id": "story-a", "backend": "codex"},
            "numbers": {"duration_ms": 120000},
        }
        paid["labels"] = {**paid["labels"], "backend": "claude"}
        store.insert_spans(otlp.parse_traces(_trace_request([paid, free])))

        rows = {row["node"]: row for row in store.node_costs()}
        assert rows["plan-qa"]["cost_turns"] == 1
        assert rows["plan-qa"]["backends"] == "claude"
        assert rows["implement-plan"]["turns"] == 1
        assert rows["implement-plan"]["cost_turns"] == 0
        assert rows["implement-plan"]["cost_usd"] is None
        assert rows["implement-plan"]["minutes"] == 2.0
        assert rows["implement-plan"]["backends"] == "codex"


def test_node_costs_counts_turns_that_priced_themselves_at_exactly_zero():
    """The failure a NULL check does not catch."""
    with _TelemetryEnv():
        free_looking = {
            "name": "agent_turn", "node": "implement-plan", "span_id": "0a" * 8,
            "labels": {"work_id": "story-a", "backend": "opencode"},
            "numbers": {"total_cost_usd": 0.0, "usage.output_tokens": 905,
                        "duration_ms": 1800000},
        }
        store.insert_spans(otlp.parse_traces(_trace_request([free_looking])))
        row = store.node_costs()[0]
        assert row["cost_turns"] == 1
        assert row["zero_cost_turns"] == 1
        assert row["cost_usd"] == 0.0


def test_a_zero_cost_turn_that_spent_no_tokens_is_not_flagged():
    """An empty turn really did cost nothing."""
    with _TelemetryEnv():
        empty = {
            "name": "agent_turn", "node": "noop", "span_id": "0b" * 8,
            "labels": {"work_id": "story-a", "backend": "opencode"},
            "numbers": {"total_cost_usd": 0.0, "usage.output_tokens": 0},
        }
        store.insert_spans(otlp.parse_traces(_trace_request([empty])))
        assert store.node_costs()[0]["zero_cost_turns"] == 0


def test_node_costs_reads_spans_ingested_before_the_columns_existed():
    with _TelemetryEnv():
        store.insert_spans(
            otlp.parse_traces(_trace_request([_turn("plan-qa", "story-a", 3.0, "07" * 8)]))
        )
        conn = store._connection()
        conn.execute("UPDATE spans SET total_cost_usd = NULL, duration_ms = NULL")
        conn.commit()

        row = store.node_costs()[0]
        assert row["cost_usd"] == 3.0 and row["minutes"] == 1.0


def _insert_legacy_metric_rows(rows: list[tuple[str, str, float, float]]) -> None:
    """Write metric rows straight into the table, bypassing ``insert_metrics``."""
    conn = store._connection()
    conn.executemany(
        "INSERT INTO metrics (run_id, name, ts, value, attrs_json) VALUES (?, ?, ?, ?, '{}')",
        rows,
    )
    conn.commit()


def test_insert_metrics_never_stores_liveness_ticks():
    """Heartbeats were ~80% of the metrics table with nothing reading their history; they live only in the ingest cache now, so the store must drop them at the door while keeping the diagnostic gauges."""
    with _TelemetryEnv():
        store.insert_metrics(
            [
                {"run_id": "r", "name": "workhorse.run.heartbeat", "ts": 100.0, "value": 1},
                {"run_id": "r", "name": "workhorse.turn.heartbeat", "ts": 100.0, "value": 1},
                {"run_id": "r", "name": "workhorse.cap_wait.heartbeat", "ts": 100.0, "value": 1},
                {"run_id": "r", "name": "workhorse.turn.idle_s", "ts": 100.0, "value": 42},
            ]
        )
        kept = store._connection().execute("SELECT name FROM metrics").fetchall()
        assert [row["name"] for row in kept] == ["workhorse.turn.idle_s"]


def test_the_never_archived_series_go_on_age_alone_with_no_archive_behind_them():
    """Every other row waits for :mod:`groom.archive` to have written it out."""
    with _TelemetryEnv():
        now = 100 * 86400
        old = now - 60 * 86400
        _insert_legacy_metric_rows(
            [
                ("r", "workhorse.run.heartbeat", old, 1),
                ("r", "workhorse.turn.heartbeat", old, 1),
                ("r", "workhorse.run.heartbeat", now - 60, 2),
            ]
        )
        store.insert_metrics(
            [
                {"run_id": "r", "name": "workhorse.turn.idle_s", "ts": old, "value": 42},
                {"run_id": "r", "name": "workhorse.gas", "ts": old, "value": 7},
            ]
        )
        store.prune(retention_days=30, now=now)
        kept = store._connection().execute(
            "SELECT name, ts FROM metrics ORDER BY name, ts"
        ).fetchall()
        assert [(row["name"], row["ts"]) for row in kept] == [
            ("workhorse.gas", old),
            ("workhorse.run.heartbeat", now - 60),
        ]


def test_prune_deletes_in_chunks_and_still_drains_everything():
    """Each chunk is its own transaction, so an OTLP write can interleave with a big prune instead of queuing behind one multi-minute DELETE."""
    with _TelemetryEnv():
        now = 30 * 86400
        old = now - 20 * 86400
        store.insert_metrics(
            [
                {"run_id": "r", "name": "workhorse.turn.idle_s", "ts": old + i, "value": i}
                for i in range(10)
            ]
        )
        store.insert_metrics(
            [{"run_id": "r", "name": "workhorse.turn.idle_s", "ts": now - 60, "value": 99}]
        )
        with patch("groom.store.retention._PRUNE_CHUNK", 3):
            removed = store.prune(retention_days=14, now=now)
        assert removed == 10
        kept = store._connection().execute("SELECT ts FROM metrics").fetchall()
        assert [row["ts"] for row in kept] == [now - 60]


def test_run_summaries_count_spans_and_errors_without_claiming_liveness():
    with _TelemetryEnv():
        store.insert_spans(
            otlp.parse_traces(
                _trace_request(
                    [
                        {"name": "plan", "node": "plan", "start": 10, "end": 11, "error": True},
                        {"name": "run:coder", "start": 5, "end": 100, "terminal": "fail"},
                    ]
                )
            )
        )
        summary = store.run_summaries(now=200.0)[0]
        assert summary["run_id"] == "run-1"
        assert summary["error_count"] == 1 and summary["span_count"] == 2
        assert "finished" not in summary


def test_prune_drops_only_old_rows():
    with _TelemetryEnv():
        store.insert_spans(
            otlp.parse_traces(
                _trace_request([{"name": "old", "start": 10, "end": 20}])
                + _trace_request([{"name": "new", "start": 2 * 86400, "end": 2 * 86400 + 5}])
            )
        )
        removed = store.prune(retention_days=1, now=20 + 2 * 86400, archived={"run-1"})
        assert removed == 1 and [s["name"] for s in store.query_spans()] == ["new"]


def test_run_dir_predicates_split_certain_test_dirs_from_merely_scratch_ones():
    for certain in (
        "/tmp/pytest-of-gabriel/pytest-1/test_x0/runs/coder",
        "/home/me/repo/.workhorse-test/runs/coder-default",
    ):
        assert store.is_test_run_dir(certain) is True
        assert store.is_scratch_run_dir(certain) is True
    assert store.is_test_run_dir("/tmp/tmpab12cd34/runs/coder-default") is False
    assert store.is_scratch_run_dir("/tmp/tmpab12cd34/runs/coder-default") is True
    for real in ("/home/me/repo/.agents/runs/coder-ACME-1", "/tmp/scratch/runs/coder"):
        assert store.is_test_run_dir(real) is False
        assert store.is_scratch_run_dir(real) is False
    assert store.is_test_run_dir("") is False and store.is_scratch_run_dir("") is False


def test_a_temp_folder_nested_under_tmp_still_marks_its_runs_scratch(monkeypatch):
    monkeypatch.setattr("tempfile.tempdir", "/tmp/user-1000")
    assert store.is_scratch_run_dir("/tmp/user-1000/tmpab12cd34/runs/coder") is True
    assert store.is_scratch_run_dir("/tmp/tmpab12cd34/runs/coder") is True
    assert store.is_scratch_run_dir("/tmp/user-1000/scratch/runs/coder") is False


def test_receivers_drop_test_run_telemetry_but_keep_real_runs():
    with _TelemetryEnv():
        client = _hermetic_client()
        try:
            for run_id, run_dir in (
                ("suite-run", "/tmp/pytest-of-me/pytest-3/test_flow0/runs/coder"),
                ("real-run", "/home/me/repo/.agents/runs/coder-ACME-1"),
            ):
                resource = {"run_id": run_id, "workflow": "coder", "run_dir": run_dir}
                assert client.post(
                    "/v1/traces",
                    content=_trace_request([{"name": "plan", "node": "plan"}], resource),
                    headers={"content-type": "application/x-protobuf"},
                ).status_code == 200
                assert client.post(
                    "/v1/logs",
                    content=_logs_request([{"body": "hi"}], resource),
                    headers={"content-type": "application/x-protobuf"},
                ).status_code == 200
                assert client.post(
                    "/v1/metrics",
                    content=metrics_request(
                        "workhorse.run.heartbeat", run_id=run_id, run_dir=run_dir
                    ),
                    headers={"content-type": "application/x-protobuf"},
                ).status_code == 200
            assert [s["run_id"] for s in store.query_spans()] == ["real-run"]
            assert [r["run_id"] for r in store.query_logs()] == ["real-run"]
            assert alerts.live_status(now=2000.0)[0]["run_id"] == "real-run"
            assert len(alerts.live_status(now=2000.0)) == 1
        finally:
            client.__exit__(None, None, None)


def test_purge_test_runs_evicts_by_run_dir_across_every_table():
    with _TelemetryEnv():
        suite = {"run_id": "suite-run", "workflow": "coder", "run_dir": "/tmp/pytest-of-me/t0/r"}
        real = {"run_id": "real-run", "workflow": "coder", "run_dir": "/home/me/repo/.agents/runs/x"}
        for resource in (suite, real):
            store.insert_spans(
                otlp.parse_traces(_trace_request([{"name": "plan", "node": "plan"}], resource))
            )
            store.insert_logs(otlp.parse_logs(_logs_request([{"body": "hi"}], resource)))
            store.insert_metrics(
                otlp.parse_metrics(
                    metrics_request(
                        "workhorse.node.elapsed_s", run_id=resource["run_id"], gauge=True
                    )
                )
            )
            store.insert_metrics(
                otlp.parse_metrics(
                    metrics_request(LIVENESS_METRICS[0], run_id=resource["run_id"], gauge=True)
                )
            )
            store.insert_turns([{
                "run_id": resource["run_id"], "node": "plan", "session_id": "s1",
                "generation": 1, "seq": 1, "ts": 100.0, "path": "p", "sha256": "d",
            }])
        assert store.test_run_ids() == {"suite-run"}

        preview = store.purge_test_runs(dry_run=True)
        assert preview == {
            "runs": 1, "spans": 1, "metrics": 1, "logs": 1, "turns": 1, "run_beats": 1,
        }
        assert len(store.query_spans()) == 2

        assert store.purge_test_runs() == preview
        assert [s["run_id"] for s in store.query_spans()] == ["real-run"]
        assert [r["run_id"] for r in store.query_logs()] == ["real-run"]
        assert [t["run_id"] for t in store.query_turns()] == ["real-run"]
        assert store.test_run_ids() == set()
        assert store.purge_test_runs()["runs"] == 0


def test_watchdog_and_giveup_fire_once_per_run():
    with _TelemetryEnv():
        spans = otlp.parse_traces(
            _trace_request(
                [
                    {"name": "agent_turn", "node": "impl", "events": ["watchdog_kill"]},
                    {"name": "qa_give_up", "node": "qa_give_up"},
                ]
            )
        )
        fired = alerts.ingest_spans(spans, now=100.0)
        assert sorted(a.rule for a in fired) == ["GAVE-UP", "WATCHDOG"]
        assert alerts.ingest_spans(spans, now=101.0) == []


def test_a_run_that_dies_pages_instead_of_quietly_leaving_the_queue_idle():
    """The gap ENDED closes: a terminal retires the run from STALL and STUCK, so the one moment when *nothing at all* is executing was the one moment nobody was told."""
    with _TelemetryEnv():
        spans = otlp.parse_traces(
            _trace_request(
                [
                    {
                        "name": "run:coder",
                        "terminal": "fail",
                        "labels": {"error.class": "TimeoutError", "error.kind": "runtime"},
                    }
                ]
            )
        )
        fired = alerts.ingest_spans(spans, now=100.0)
        assert [a.rule for a in fired] == ["ENDED"]
        assert "fail" in fired[0].message and "TimeoutError" in fired[0].message
        assert alerts.ingest_spans(spans, now=101.0) == []
        assert alerts.check_time_rules(now=100.0 + 100 * 60) == []


def test_a_run_that_finishes_cleanly_says_so_rather_than_reporting_a_failure():
    with _TelemetryEnv():
        fired = alerts.ingest_spans(
            otlp.parse_traces(_trace_request([{"name": "run:coder", "terminal": "terminal"}])),
            now=100.0,
        )
        assert [a.rule for a in fired] == ["ENDED"]
        assert "finished" in fired[0].message


def test_a_resumed_run_pages_again_when_the_new_session_ends():
    """``run_id`` is the run dir, so a resume reuses it."""
    with _TelemetryEnv():
        ended = otlp.parse_traces(
            _trace_request([{"name": "run:coder", "start": 5, "end": 100, "terminal": "fail"}])
        )
        assert [a.rule for a in alerts.ingest_spans(ended, now=100.0)] == ["ENDED"]
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.run.heartbeat", ts=200.0)), now=200.0
        )
        again = otlp.parse_traces(
            _trace_request([{"name": "run:coder", "start": 150, "end": 300, "terminal": "fail"}])
        )
        assert [a.rule for a in alerts.ingest_spans(again, now=300.0)] == ["ENDED"]


def test_churn_fires_on_node_repeats_and_resets_on_refuel():
    with _TelemetryEnv(), patch.dict(os.environ, {"GROOM_CHURN_REPEATS": "3"}):
        one_visit = otlp.parse_traces(
            _trace_request([{"name": "fix", "node": "fix", "start": 1, "end": 2}])
        )
        assert alerts.ingest_spans(one_visit, now=10.0) == []
        assert alerts.ingest_spans(one_visit, now=11.0) == []
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.gas.refuels")), now=12.0
        )
        assert alerts.ingest_spans(one_visit, now=13.0) == []
        assert alerts.ingest_spans(one_visit, now=14.0) == []
        fired = alerts.ingest_spans(one_visit, now=15.0)
        assert [a.rule for a in fired] == ["CHURN"]


def test_a_drain_iterating_over_its_worklist_is_not_churn():
    """Regression: okf-builder's drain paged as CHURN on its fifth item."""
    with _TelemetryEnv(), patch.dict(os.environ, {"GROOM_CHURN_REPEATS": "3"}):
        for index, target in enumerate(["cli:yin", "cli:yin-preflight", "server:api", "env:local"]):
            drain = otlp.parse_traces(
                _trace_request(
                    [
                        {
                            "name": node,
                            "node": node,
                            "seq": index * 3 + offset,
                            "labels": {"work_id": target, "progress": f"{index}/9"},
                        }
                        for offset, node in enumerate(["select_item", "investigate", "record"])
                    ]
                )
            )
            assert alerts.ingest_spans(drain, now=10.0 + index) == []


def test_audit_packet_iteration_is_not_churn():
    """Regression: the audit sub-flow paged as CHURN on its fifth packet."""
    happy_digests = [f"pkt-{index:02d}" for index in range(6)]
    with _TelemetryEnv(), patch.dict(os.environ, {"GROOM_CHURN_REPEATS": "5"}):
        for index, digest in enumerate(happy_digests):
            audit_pass = otlp.parse_traces(
                _trace_request(
                    [
                        {
                            "name": node,
                            "node": node,
                            "seq": index * 2 + offset,
                            "labels": {"packet_digest": digest},
                        }
                        for offset, node in enumerate(["assess_audit", "behavior-audit"])
                    ]
                )
            )
            assert alerts.ingest_spans(audit_pass, now=10.0 + index) == [], (
                f"audit pass {index} ({digest}) should not churn"
            )

        stuck = [
            {"name": "behavior-audit", "node": "behavior-audit", "seq": seq,
             "labels": {"packet_digest": "pkt-stuck"}}
            for seq in range(5)
        ]
        fired = []
        for span in stuck:
            fired.extend(alerts.ingest_spans(
                otlp.parse_traces(_trace_request([span])), now=20.0 + stuck.index(span),
            ))
        assert [a.rule for a in fired] == ["CHURN"], fired
        assert "on the same work" in fired[0].message


def test_rescan_coverage_is_not_churn():
    """Regression: okf-builder's coverage re-scan paged as CHURN on its fifth round."""
    with _TelemetryEnv(), patch.dict(os.environ, {"GROOM_CHURN_REPEATS": "5"}):
        for index in range(6):
            rescan_round = f"round-{index}"
            rescan_pass = otlp.parse_traces(
                _trace_request(
                    [
                        {
                            "name": "recheck-coverage",
                            "node": "recheck-coverage",
                            "seq": index,
                            "labels": {
                                "work_id": "",
                                "progress": "50/100",
                                "rescan_round": rescan_round,
                                "service": "acme",
                            },
                        }
                    ]
                )
            )
            assert alerts.ingest_spans(rescan_pass, now=10.0 + index) == [], (
                f"rescan pass {index} ({rescan_round}) should not churn"
            )

        stuck = [
            {"name": "recheck-coverage", "node": "recheck-coverage", "seq": seq,
             "labels": {"work_id": "", "progress": "50/100",
                        "rescan_round": "round-stuck", "service": "acme"}}
            for seq in range(5)
        ]
        fired = []
        for span in stuck:
            fired.extend(alerts.ingest_spans(
                otlp.parse_traces(_trace_request([span])), now=20.0 + stuck.index(span),
            ))
        assert [a.rule for a in fired] == ["CHURN"], fired
        assert "on the same work" in fired[0].message


def test_churn_still_fires_when_the_same_work_repeats():
    """The condition the rule exists for, now stated precisely: the same node completing again and again for the SAME unit of work."""
    with _TelemetryEnv(), patch.dict(os.environ, {"GROOM_CHURN_REPEATS": "3"}):
        stuck_item = [
            {"name": "investigate", "node": "investigate", "seq": seq,
             "labels": {"work_id": "server:api", "progress": "2/16"}}
            for seq in range(3)
        ]
        assert alerts.ingest_spans(otlp.parse_traces(_trace_request(stuck_item[:1])), now=10.0) == []
        assert alerts.ingest_spans(otlp.parse_traces(_trace_request(stuck_item[1:2])), now=11.0) == []
        fired = alerts.ingest_spans(otlp.parse_traces(_trace_request(stuck_item[2:])), now=12.0)
        assert [a.rule for a in fired] == ["CHURN"]
        assert "on the same work" in fired[0].message
        moved_on = _trace_request(
            [{"name": "investigate", "node": "investigate", "seq": 9,
              "labels": {"work_id": "env:local", "progress": "3/16"}}]
        )
        alerts.ingest_spans(otlp.parse_traces(moved_on), now=13.0)
        assert "CHURN" not in state.RUNS["run-1"].fired


def test_a_reload_cut_visit_is_not_a_completed_repeat():
    """An operator pushing fixes into a broken flow must not page for churn."""
    with _TelemetryEnv(), patch.dict(os.environ, {"GROOM_CHURN_REPEATS": "3"}):
        for seq in range(6):
            reloaded = otlp.parse_traces(
                _trace_request(
                    [{"name": "implement", "node": "implement", "seq": seq, "cut": "reload",
                      "labels": {"work_id": "story-4"}}]
                )
            )
            assert alerts.ingest_spans(reloaded, now=10.0 + seq) == []


def test_a_cut_turn_is_a_completed_turn_not_a_watchdog_kill():
    """`reload_kill` and `watchdog_kill` both end a streaming turn, and only one of them is a failure."""
    with _TelemetryEnv():
        cut_turn = otlp.parse_traces(
            _trace_request(
                [{"name": "agent_turn", "node": "implement", "events": ["reload_kill"],
                  "numbers": {"usage.output_tokens": 4200, "total_cost_usd": 1.5}}]
            )
        )
        assert alerts.ingest_spans(cut_turn, now=100.0) == []
        assert state.RUNS["run-1"].fired == set()
        store.insert_spans(cut_turn)
        spend = store.node_costs(run="run-1")
        assert [(row["node"], row["turns"], row["cost_usd"], row["output_tokens"])
                for row in spend] == [("implement", 1, 1.5, 4200)]


def test_agent_turn_retries_do_not_count_as_churn():
    with _TelemetryEnv(), patch.dict(os.environ, {"GROOM_CHURN_REPEATS": "2"}):
        turns = otlp.parse_traces(
            _trace_request(
                [{"name": "agent_turn", "node": "impl"}, {"name": "agent_turn", "node": "impl"}]
            )
        )
        assert alerts.ingest_spans(turns, now=10.0) == []


def test_stall_fires_on_silence_but_heartbeat_suppresses_it():
    with _TelemetryEnv():
        spans = otlp.parse_traces(_trace_request([{"name": "plan", "node": "plan"}]))
        alerts.ingest_spans(spans, now=1000.0)
        assert alerts.check_time_rules(now=1000.0 + 59) == []
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.cap_wait.heartbeat", ts=1050.0)),
            now=1050.0,
        )
        assert alerts.check_time_rules(now=1050.0 + 59) == []
        fired = alerts.check_time_rules(now=1050.0 + 61)
        assert [a.rule for a in fired] == ["STALL"]


def test_stall_retires_when_the_run_emits_again_and_can_refire():
    """Regression: a host that idle-slept past the stall window left its run badged STALL forever, however healthily it resumed."""
    with _TelemetryEnv():
        spans = otlp.parse_traces(_trace_request([{"name": "plan", "node": "plan"}]))
        alerts.ingest_spans(spans, now=1000.0)
        woke = 1000.0 + 100 * 60
        assert [a.rule for a in alerts.check_time_rules(now=woke)] == ["STALL"]

        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.run.heartbeat", ts=woke)), now=woke
        )
        assert "STALL" not in state.RUNS["run-1"].fired
        assert alerts.check_time_rules(now=woke + 30) == []

        assert [a.rule for a in alerts.check_time_rules(now=woke + 61)] == ["STALL"]


def test_stuck_retires_when_the_node_finally_closes():
    """STUCK says a node is open past the threshold."""
    with _TelemetryEnv(), patch.dict(
        os.environ, {"GROOM_STALL_MIN": "90", "GROOM_STUCK_MIN": "75"}
    ):
        now = 1000.0
        for name, value in (("workhorse.node.active", 1), ("workhorse.node.elapsed_s", 76 * 60)):
            alerts.ingest_metrics(
                otlp.parse_metrics(
                    metrics_request(name, value=value, node="investigate", gauge=True)
                ),
                now=now,
            )
        assert [a.rule for a in alerts.check_time_rules(now=now)] == ["STUCK"]

        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request("workhorse.node.active", value=0, node="investigate", gauge=True)
            ),
            now=now + 60,
        )
        assert "STUCK" not in state.RUNS["run-1"].fired


def test_explicit_wait_suppresses_stuck_and_clears_stale_turn_idle() -> None:
    with _TelemetryEnv(), patch.dict(
        os.environ, {"GROOM_STALL_MIN": "90", "GROOM_STUCK_MIN": "75"}
    ):
        now = 1000.0
        points = []
        for name, value, attrs_map in (
            ("workhorse.node.active", 1, {}),
            ("workhorse.node.elapsed_s", 180 * 60, {}),
            ("workhorse.turn.idle_s", 0, {}),
            ("workhorse.turn.active", 0, {}),
            ("workhorse.wait.active", 1, {"wait_kind": "operator"}),
            ("workhorse.wait.elapsed_s", 180 * 60, {"wait_kind": "operator"}),
        ):
            points.extend(
                otlp.parse_metrics(
                    metrics_request(
                        name,
                        value=value,
                        node="write_story",
                        gauge=True,
                        attrs=attrs_map,
                    )
                )
            )
        alerts.ingest_metrics(points, now=now)

        run = state.RUNS["run-1"]
        assert run.wait_kind == "operator"
        assert run.wait_elapsed_s == 180 * 60
        assert run.turn_active is False
        assert run.turn_idle_s == 0
        assert [alert.rule for alert in alerts.check_time_rules(now=now)] == ["WAITING"]


def test_an_operator_gate_pages_the_moment_it_opens() -> None:
    with _TelemetryEnv():
        fired = alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.node.active", value=1, node="review_plan", gauge=True
                )
            )
            + otlp.parse_metrics(
                metrics_request(
                    "workhorse.wait.active",
                    value=1,
                    node="review_plan",
                    gauge=True,
                    attrs={"wait_kind": "operator"},
                )
            ),
            now=1000.0,
        )
        assert [alert.rule for alert in fired] == ["BLOCKED"]
        assert "review_plan" in fired[0].message


def test_a_restart_rehydrates_an_already_open_wait_from_the_heartbeat() -> None:
    """Every heartbeat carries the current block state so a collector joining mid-wait needs no cache."""
    attrs = {
        "wait_kind": "operator",
        "wait_id": "1",
        "gate_path": "docs/gate.md",
        "gate_question": "Proceed?",
    }
    with _TelemetryEnv():
        fired = alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.run.heartbeat",
                    value=1,
                    node="review_plan",
                    attrs=attrs,
                )
            )
            + otlp.parse_metrics(
                metrics_request(
                    "workhorse.wait.elapsed_s",
                    value=180 * 60,
                    node="review_plan",
                    gauge=True,
                    attrs=attrs,
                )
            ),
            now=1000.0,
        )
        run = state.RUNS["run-1"]
        assert run.wait_kind == "operator"
        assert run.wait_elapsed_s == 180 * 60
        assert run.wait_gate_path == "docs/gate.md"
        assert run.wait_gate_question == "Proceed?"
        assert [alert.rule for alert in fired] == ["BLOCKED"]


def test_a_replayed_elapsed_tick_does_not_reopen_a_closed_wait() -> None:
    attrs = {"wait_kind": "operator", "gate_path": "docs/gate.md", "gate_question": "Proceed?"}
    with _TelemetryEnv():
        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.wait.active", value=1, node="review_plan", gauge=True, attrs=attrs
                )
            )
            + otlp.parse_metrics(
                metrics_request(
                    "workhorse.wait.elapsed_s",
                    value=180 * 60,
                    node="review_plan",
                    gauge=True,
                    attrs=attrs,
                )
            ),
            now=1000.0,
        )
        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.wait.active", value=0, node="review_plan", gauge=True, attrs=attrs
                )
            ),
            now=1010.0,
        )
        fired = alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.wait.elapsed_s",
                    value=180 * 60,
                    node="review_plan",
                    gauge=True,
                    attrs=attrs,
                )
            ),
            now=1020.0,
        )
        run = state.RUNS["run-1"]
        assert run.wait_kind == ""
        assert run.wait_elapsed_s == 0
        assert "BLOCKED" not in run.fired
        assert [alert.rule for alert in fired] == []


def test_a_cap_wait_pages_nobody() -> None:
    """The runner throttling itself is not a question anyone can answer."""
    with _TelemetryEnv(), patch.dict(os.environ, {"GROOM_WAIT_MIN": "30"}):
        fired = alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.wait.active",
                    value=1,
                    node="run_qa",
                    gauge=True,
                    attrs={"wait_kind": "cap"},
                )
            )
            + otlp.parse_metrics(
                metrics_request(
                    "workhorse.wait.elapsed_s",
                    value=600 * 60,
                    node="run_qa",
                    gauge=True,
                    attrs={"wait_kind": "cap"},
                )
            ),
            now=1000.0,
        )
        assert fired == []
        assert alerts.check_time_rules(now=1000.0) == []


def test_an_unanswered_gate_pages_again_once_it_has_waited_too_long() -> None:
    with _TelemetryEnv(), patch.dict(os.environ, {"GROOM_WAIT_MIN": "30"}):
        now = 1000.0
        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.wait.active",
                    value=1,
                    node="review_plan",
                    gauge=True,
                    attrs={"wait_kind": "operator"},
                )
            ),
            now=now,
        )
        assert alerts.check_time_rules(now=now) == []

        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.wait.elapsed_s",
                    value=31 * 60,
                    node="review_plan",
                    gauge=True,
                    attrs={"wait_kind": "operator"},
                )
            ),
            now=now,
        )
        assert [alert.rule for alert in alerts.check_time_rules(now=now)] == ["WAITING"]
        assert alerts.check_time_rules(now=now + 60) == []


def test_answering_the_gate_retires_both_pages() -> None:
    with _TelemetryEnv(), patch.dict(os.environ, {"GROOM_WAIT_MIN": "30"}):
        now = 1000.0
        for name, value in (("workhorse.wait.active", 1), ("workhorse.wait.elapsed_s", 31 * 60)):
            alerts.ingest_metrics(
                otlp.parse_metrics(
                    metrics_request(
                        name,
                        value=value,
                        node="review_plan",
                        gauge=True,
                        attrs={"wait_kind": "operator"},
                    )
                ),
                now=now,
            )
        alerts.check_time_rules(now=now)
        assert {"BLOCKED", "WAITING"} <= state.RUNS["run-1"].fired

        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.wait.active",
                    value=0,
                    node="review_plan",
                    gauge=True,
                    attrs={"wait_kind": "operator"},
                )
            ),
            now=now + 60,
        )
        assert not {"BLOCKED", "WAITING"} & state.RUNS["run-1"].fired


def test_parent_subflow_node_active_does_not_clear_an_open_wait() -> None:
    """Subflows keep parent node.active=1 series alongside child waits in the same OTLP export."""
    with _TelemetryEnv():
        now = 1000.0
        fired = alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request("workhorse.node.active", value=1, node="qa", gauge=True)
            )
            + otlp.parse_metrics(
                metrics_request(
                    "workhorse.run.heartbeat",
                    value=1,
                    node="review",
                    attrs={
                        "wait_kind": "operator",
                        "wait_id": "1",
                        "gate_path": "docs/context.md",
                        "gate_question": "qa-review hit 20m limit",
                    },
                )
            ),
            now=now,
        )
        run = state.RUNS["run-1"]
        assert [alert.rule for alert in fired] == ["BLOCKED"]
        assert run.wait_kind == "operator"
        assert run.wait_gate_path == "docs/context.md"
        assert run.wait_gate_question == "qa-review hit 20m limit"


def test_a_wait_never_explicitly_closed_clears_on_the_next_unblocked_heartbeat() -> None:
    """An unblocked heartbeat omits wait_kind and clears any prior open wait."""
    with _TelemetryEnv():
        now = 1000.0
        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.wait.active",
                    value=1,
                    node="program_review",
                    gauge=True,
                    attrs={"wait_kind": "operator", "gate_path": "docs/BLOCKED.md",
                           "gate_question": "14 reviews?"},
                )
            ),
            now=now,
        )
        assert state.RUNS["run-1"].wait_kind == "operator"

        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.run.heartbeat", value=1, node="define-new-direction"
                )
            ),
            now=now + 60,
        )

        run = state.RUNS["run-1"]
        assert run.wait_kind == ""
        assert run.wait_gate_path == ""
        assert not {"BLOCKED", "WAITING"} & run.fired


def test_streaming_turn_uses_idleness_not_total_node_age_for_stuck() -> None:
    with _TelemetryEnv(), patch.dict(
        os.environ, {"GROOM_STALL_MIN": "90", "GROOM_STUCK_MIN": "75"}
    ):
        now = 1000.0
        points = []
        for name, value in (
            ("workhorse.node.active", 1),
            ("workhorse.node.elapsed_s", 180 * 60),
            ("workhorse.turn.active", 1),
            ("workhorse.turn.elapsed_s", 180 * 60),
            ("workhorse.turn.idle_s", 10),
        ):
            points.extend(
                otlp.parse_metrics(
                    metrics_request(name, value=value, node="plan", gauge=True)
                )
            )
        alerts.ingest_metrics(points, now=now)
        assert alerts.check_time_rules(now=now) == []

        idle = otlp.parse_metrics(
            metrics_request(
                "workhorse.turn.idle_s",
                value=76 * 60,
                node="plan",
                gauge=True,
            )
        )
        alerts.ingest_metrics(idle, now=now)
        assert [alert.rule for alert in alerts.check_time_rules(now=now)] == ["STUCK"]


def _compactions(value: float, node: str = "plan") -> list[dict]:
    return otlp.parse_metrics(
        metrics_request("workhorse.turn.compactions", value=value, node=node, gauge=True)
    )


def test_the_compaction_metric_passes_through_the_otlp_decode() -> None:
    points = _compactions(4)
    assert [(p["name"], p["value"], p["attrs"]["node"]) for p in points] == [
        ("workhorse.turn.compactions", 4.0, "plan")
    ]


def test_a_turn_that_compacts_four_times_pages_once_and_again_after_the_turn_ends() -> None:
    with _TelemetryEnv():
        for count in (1, 2, 3):
            assert alerts.ingest_metrics(_compactions(count), now=1000.0) == []
        fired = alerts.ingest_metrics(_compactions(4), now=1000.0)
        assert [a.rule for a in fired] == ["COMPACT-LOOP"]
        assert "'plan' compacted 4 times in one turn" in fired[0].message
        assert alerts.ingest_metrics(_compactions(5), now=1001.0) == []
        ended = otlp.parse_metrics(
            metrics_request("workhorse.turn.active", value=0, node="plan", gauge=True)
        )
        assert alerts.ingest_metrics(ended, now=1002.0) == []
        assert [a.rule for a in alerts.ingest_metrics(_compactions(4), now=1003.0)] == ["COMPACT-LOOP"]


def test_the_compact_loop_threshold_reads_its_environment_knob(monkeypatch) -> None:
    monkeypatch.setenv("GROOM_COMPACT_LOOP_AT", "2")
    with _TelemetryEnv():
        assert alerts.ingest_metrics(_compactions(1), now=1000.0) == []
        assert [a.rule for a in alerts.ingest_metrics(_compactions(2), now=1000.0)] == ["COMPACT-LOOP"]


def test_compact_loop_is_an_attention_event() -> None:
    from groom.attention import DEFAULT_EVENTS, RULE_EVENTS

    assert RULE_EVENTS["COMPACT-LOOP"] == "compact-loop"
    assert "compact-loop" in DEFAULT_EVENTS.split(",")


def test_pyflow_activity_label_is_consumed_without_legacy_prefix() -> None:
    with _TelemetryEnv():
        points = otlp.parse_metrics(
            metrics_request(
                "workhorse.run.heartbeat",
                node="plan",
                attrs={"activity": "planning story A"},
            )
        )
        alerts.ingest_metrics(points, now=1000.0)
        assert state.RUNS["run-1"].activity == "planning story A"


def test_the_hot_cache_follows_the_cli_the_last_turn_actually_used() -> None:
    """The ladder picks a backend per turn and falls through when one is capped, so "which CLI is this run using" is a property of the last turn, not of the run."""
    with _TelemetryEnv():
        alerts.ingest_spans(
            otlp.parse_traces(
                _trace_request([{
                    "name": "agent_turn",
                    "labels": {"backend": "claude", "model": "claude-sonnet-5"},
                }])
            ),
            now=1000.0,
        )
        assert (state.RUNS["run-1"].backend, state.RUNS["run-1"].model) == (
            "claude", "claude-sonnet-5",
        )

        alerts.ingest_spans(
            otlp.parse_traces(
                _trace_request([{
                    "name": "agent_turn",
                    "labels": {"backend": "codex", "model": "gpt-5"},
                }])
            ),
            now=1001.0,
        )
        assert (state.RUNS["run-1"].backend, state.RUNS["run-1"].model) == ("codex", "gpt-5")

        alerts.ingest_spans(
            otlp.parse_traces(_trace_request([{"name": "plan", "node": "plan"}])), now=1002.0
        )
        assert state.RUNS["run-1"].backend == "codex"


def test_turn_heartbeat_suppresses_stall_during_a_long_agent_turn():
    """Regression: a legitimately long agent turn used to page as a STALL."""
    with _TelemetryEnv():
        spans = otlp.parse_traces(_trace_request([{"name": "plan", "node": "plan"}]))
        alerts.ingest_spans(spans, now=1000.0)
        for second in range(0, 12_000, 10):
            alerts.ingest_metrics(
                otlp.parse_metrics(metrics_request("workhorse.turn.heartbeat", ts=1000.0 + second)),
                now=1000.0 + second,
            )
        assert alerts.check_time_rules(now=1000.0 + 11_990 + 10) == []


def test_run_heartbeat_suppresses_stall_for_a_buffered_script_node():
    """A script node runs as a captured subprocess: no stream, so no turn heartbeat."""
    with _TelemetryEnv():
        alerts.ingest_spans(
            otlp.parse_traces(_trace_request([{"name": "prepare", "node": "prepare"}])),
            now=1000.0,
        )
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.run.heartbeat", ts=1000.0 + 100 * 60)),
            now=1000.0 + 100 * 60,
        )
        assert alerts.check_time_rules(now=1000.0 + 100 * 60 + 30) == []


def test_stuck_fires_when_alive_but_parked_in_one_node():
    """The case a script-heavy workflow actually hits: the process is fine, the node just never finishes."""
    with _TelemetryEnv(), patch.dict(
        os.environ, {"GROOM_STALL_MIN": "90", "GROOM_STUCK_MIN": "75"}
    ):
        now = 1000.0
        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request("workhorse.node.active", value=1, node="select_item", gauge=True)
            ),
            now=now,
        )
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.run.heartbeat")), now=now
        )
        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.node.elapsed_s", value=74 * 60, node="select_item", gauge=True
                )
            ),
            now=now,
        )
        assert alerts.check_time_rules(now=now) == []
        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.node.elapsed_s", value=76 * 60, node="select_item", gauge=True
                )
            ),
            now=now,
        )
        fired = alerts.check_time_rules(now=now)
        assert [a.rule for a in fired] == ["STUCK"]
        assert "select_item" in fired[0].message
        assert alerts.check_time_rules(now=now + 60) == []


def test_node_active_gauge_tracks_where_the_run_is_and_clears_on_completion():
    with _TelemetryEnv():
        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request("workhorse.node.active", value=1, node="prepare", gauge=True)
            ),
            now=1000.0,
        )
        assert state.RUNS["run-1"].current_node == "prepare"
        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request("workhorse.node.active", value=0, node="prepare", gauge=True)
            ),
            now=1001.0,
        )
        assert state.RUNS["run-1"].current_node == ""


def test_the_open_step_keeps_the_flow_and_state_it_runs_in_until_it_closes():
    where = {"flow": "qa", "state": "start"}
    with _TelemetryEnv():
        for name, value, now in (
            ("workhorse.node.active", 1, 1000.0),
            ("workhorse.run.heartbeat", 1, 1001.0),
        ):
            alerts.ingest_metrics(
                otlp.parse_metrics(
                    metrics_request(
                        name,
                        value=value,
                        node="ensure_stack",
                        gauge=name.endswith("active"),
                        attrs=where,
                    )
                ),
                now=now,
            )
            run = state.RUNS["run-1"]
            assert (run.current_flow, run.current_state, run.current_node) == (
                "qa",
                "start",
                "ensure_stack",
            )
        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.node.active",
                    value=0,
                    node="ensure_stack",
                    gauge=True,
                    attrs=where,
                )
            ),
            now=1002.0,
        )
        run = state.RUNS["run-1"]
        assert (run.current_flow, run.current_state, run.current_node) == ("", "", "")


def test_a_stale_zero_does_not_blank_the_node_now_running():
    """Gauges re-export their last value, so a 0 for an already-superseded node can arrive after the next node has opened."""
    with _TelemetryEnv():
        for name, value, node in (
            ("workhorse.node.active", 1, "prepare"),
            ("workhorse.node.active", 1, "select_item"),
            ("workhorse.node.active", 0, "prepare"),
        ):
            alerts.ingest_metrics(
                otlp.parse_metrics(metrics_request(name, value=value, node=node, gauge=True)),
                now=1000.0,
            )
        assert state.RUNS["run-1"].current_node == "select_item"


def test_live_status_reports_the_open_node_that_has_no_span():
    """The whole point: a run parked in a node has NO row in `spans` for it (the span writes on completion), yet live_status still says where it is — from the ingest cache, since the heartbeat that named the node is never stored."""
    with _TelemetryEnv():
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.run.heartbeat", node="select_item")),
            now=2000.0,
        )
        alerts.ingest_metrics(
            otlp.parse_metrics(
                metrics_request(
                    "workhorse.node.elapsed_s", value=1800.0, node="select_item", gauge=True
                )
            ),
            now=2000.0,
        )
        assert store.query_spans(node="select_item") == []
        rows = alerts.live_status(now=2000.0)
        assert len(rows) == 1
        assert rows[0]["node"] == "select_item"
        assert rows[0]["node_elapsed_s"] == 1800.0
        assert rows[0]["status"] == "alive"


def test_live_status_row_shape_is_the_cli_json_contract():
    """``groom status --json`` prints these rows verbatim, so the keys are a public contract — the exact shape the old store-backed query returned."""
    with _TelemetryEnv():
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.run.heartbeat", node="impl")),
            now=2000.0,
        )
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.gas", value=37.0, gauge=True)),
            now=2000.0,
        )
        (row,) = alerts.live_status(now=2000.0)
        assert list(row) == [
            "run_id", "workflow", "run_dir", "node", "node_elapsed_s",
            "turn_active", "turn_elapsed_s", "turn_idle_s",
            "wait_kind", "wait_elapsed_s", "gas", "last_beat_ts", "pid", "status", "question",
        ]
        assert row["gas"] == 37.0
        assert row["last_beat_ts"] == 2000.0


def test_live_status_marks_a_run_dead_once_the_heartbeat_stops():
    with _TelemetryEnv():
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.run.heartbeat", node="investigate")),
            now=2000.0,
        )
        rows = alerts.live_status(now=2000.0 + status.DEAD_AFTER_S + 1)
        assert rows[0]["status"] == "dead"
        assert rows[0]["node"] == "investigate"


def test_live_status_reads_an_ended_run_as_done_while_its_heartbeat_is_fresh():
    """An ended run leaves the live set at once: its newest heartbeat is not after its ending."""
    with _TelemetryEnv():
        alerts.ingest_spans(
            otlp.parse_traces(_trace_request([{"name": "run:coder", "terminal": "terminal", "end": 2000.0}])),
            now=2000.0,
        )
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.run.heartbeat", node="impl", ts=1990.0)),
            now=2000.0,
        )
        (row,) = alerts.live_status(now=2000.0)
        assert row["status"] == "done"
        assert alerts.live_run_ids(now=2000.0) == set()


def test_live_run_ids_are_the_ones_beating_now():
    """The only liveness question groom asks, answered from the ingest cache — memory-only now, so a groom that just restarted reports nothing until each run's next export lands (the accepted cost of not persisting ticks)."""
    with _TelemetryEnv():
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.run.heartbeat", node="impl")),
            now=2000.0,
        )
        assert alerts.live_run_ids(now=2000.0) == {"run-1"}
        assert alerts.live_run_ids(now=2000.0 + status.DEAD_AFTER_S + 1) == set()


def test_live_status_keeps_the_newest_beat():
    """An out-of-order batch must not roll ``last_beat_ts`` backwards — the newest producer stamp is the one the status line ages against."""
    with _TelemetryEnv():
        for ts in (3000.0, 2000.0):
            alerts.ingest_metrics(
                otlp.parse_metrics(metrics_request("workhorse.run.heartbeat", ts=ts)),
                now=3000.0,
            )
        (row,) = alerts.live_status(now=3000.0)
        assert row["last_beat_ts"] == 3000.0


def test_run_dir_survives_decode_and_storage():
    """A span must lead back to its artifacts (prompt.md / output.json) in one hop — that join is what a hosted trace backend cannot do."""
    with _TelemetryEnv():
        spans = otlp.parse_traces(
            _trace_request(
                [{"name": "prepare", "node": "prepare"}],
                resource={"run_id": "run-1", "workflow": "okf", "run_dir": "/runs/okf-1"},
            )
        )
        assert spans[0]["run_dir"] == "/runs/okf-1"
        store.insert_spans(spans)
        assert store.query_spans(run="run-1")[0]["run_dir"] == "/runs/okf-1"


def test_old_live_run_does_not_fire_an_age_alert():
    with _TelemetryEnv():
        spans = otlp.parse_traces(_trace_request([{"name": "plan", "node": "plan"}]))
        alerts.ingest_spans(spans, now=0.0)
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.run.heartbeat", ts=25 * 3600 - 5)),
            now=25 * 3600 - 5,
        )

        assert alerts.check_time_rules(now=25 * 3600) == []


def test_terminal_run_does_not_fire_absence_rules():
    with _TelemetryEnv(), patch.dict(os.environ, {"GROOM_STALL_MIN": "1"}):
        spans = otlp.parse_traces(_trace_request([{"name": "plan", "node": "plan"}]))
        alerts.ingest_spans(spans, now=0.0)
        root = otlp.parse_traces(
            _trace_request([{"name": "run:coder", "terminal": "terminal"}])
        )
        alerts.ingest_spans(root, now=1.0)
        assert alerts.check_time_rules(now=48 * 3600) == []


def test_a_resumed_run_clears_the_previous_sessions_terminal():
    """``--resume-run`` reuses the run_id, and a root span only exports when it ENDS — so there is no "new session started" event."""
    with _TelemetryEnv():
        root = otlp.parse_traces(
            _trace_request([{"name": "run:coder", "terminal": "interrupted", "end": 100.0}])
        )
        alerts.ingest_spans(root, now=100.0)
        run = state.RUNS["run-1"]
        assert (run.terminal, run.terminal_ts) == ("interrupted", 100.0)
        run.fired.add("STALL")

        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.run.heartbeat", ts=200.0)),
            now=200.0,
        )
        assert (run.terminal, run.terminal_ts) == ("", 0.0)
        assert run.fired == set()


def test_a_signal_older_than_the_terminal_does_not_revive_the_run():
    """The inverse guard: telemetry that predates the root span is the same session's backlog, not a resume, and must leave the verdict standing."""
    with _TelemetryEnv():
        root = otlp.parse_traces(
            _trace_request([{"name": "run:coder", "terminal": "terminal", "end": 100.0}])
        )
        alerts.ingest_spans(root, now=100.0)
        alerts.ingest_metrics(
            otlp.parse_metrics(metrics_request("workhorse.run.heartbeat", ts=50.0)),
            now=100.0,
        )
        assert state.RUNS["run-1"].terminal == "terminal"


def test_notify_posts_to_ntfy_and_webhook_when_configured():
    calls = []

    def fake_urlopen(request, timeout=0):
        calls.append((request.full_url, request.data))

        class _Resp:
            def close(self):
                pass

        return _Resp()

    with patch.dict(
        os.environ,
        {"GROOM_NTFY_TOPIC": "my-topic", "GROOM_WEBHOOK_URL": "http://hook.local/x"},
    ), patch.object(notify.urllib.request, "urlopen", fake_urlopen):
        notify.push("groom: STALL", "run-1 silent for 95 min")
    assert calls[0][0] == "https://ntfy.sh/my-topic"
    assert b"silent for 95 min" in calls[0][1]
    assert calls[1][0] == "http://hook.local/x"
    assert b"groom: STALL" in calls[1][1]


def test_notify_noop_without_config_and_swallows_errors():
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("GROOM_NTFY_TOPIC", None)
        os.environ.pop("GROOM_WEBHOOK_URL", None)
        with patch.object(notify.urllib.request, "urlopen") as urlopen:
            notify.push("t", "m")
        urlopen.assert_not_called()
    with patch.dict(os.environ, {"GROOM_NTFY_TOPIC": "t"}), patch.object(
        notify.urllib.request, "urlopen", side_effect=OSError("down")
    ):
        notify.push("t", "m")


def test_v1_traces_receiver_stores_spans_and_fires_alerts():
    with _TelemetryEnv(), patch.object(notify, "push") as push:
        client = _hermetic_client()
        try:
            body = _trace_request(
                [{"name": "agent_turn", "node": "impl", "events": ["watchdog_kill"]}]
            )
            resp = client.post(
                "/v1/traces", content=body, headers={"Content-Type": "application/x-protobuf"}
            )
        finally:
            client.__exit__(None, None, None)
        assert resp.status_code in (200, 201)
        assert store.query_spans(run="run-1")[0]["name"] == "agent_turn"
        assert push.call_args[0][0] == "groom: WATCHDOG"
        assert "run-1" in state.RUNS


def test_v1_metrics_receiver_records_heartbeat():
    with _TelemetryEnv():
        client = _hermetic_client()
        try:
            resp = client.post(
                "/v1/metrics",
                content=metrics_request("workhorse.cap_wait.heartbeat"),
                headers={"Content-Type": "application/x-protobuf"},
            )
        finally:
            client.__exit__(None, None, None)
        assert resp.status_code in (200, 201)
        assert state.RUNS["run-1"].last_beat_ts > 0


def test_heartbeats_reach_api_live_without_ever_touching_the_metrics_table():
    """The whole Part-2 contract in one round trip: a posted heartbeat leaves no row behind, yet ``/api/live`` — what ``groom status`` reads over HTTP — reports the run with the node the beat carried."""
    with _TelemetryEnv():
        client = _hermetic_client()
        try:
            resp = client.post(
                "/v1/metrics",
                content=metrics_request(
                    "workhorse.run.heartbeat",
                    node="select_item",
                    run_dir="/home/me/repo/.agents/runs/okf-1",
                ),
                headers={"Content-Type": "application/x-protobuf"},
            )
            assert resp.status_code == 200
            count = store._connection().execute("SELECT COUNT(*) FROM metrics").fetchone()[0]
            assert count == 0
            rows = client.get("/api/live").json()
        finally:
            client.__exit__(None, None, None)
        assert len(rows) == 1
        assert rows[0]["run_id"] == "run-1"
        assert rows[0]["node"] == "select_item"
        assert rows[0]["last_beat_ts"] == 2000.0
        assert alerts.live_status(run="other") == []


def test_startup_hooks_never_touch_the_store_synchronously():
    """The 8-minute "Waiting for application startup" was ``store.prune()`` run inline in an ``on_startup`` hook, before the port bound."""
    with _TelemetryEnv(), patch.object(store, "prune") as pruned:
        client = _hermetic_client()
        try:
            assert client.get("/api/live").status_code == 200
        finally:
            client.__exit__(None, None, None)
        assert pruned.call_count == 0


def test_the_receivers_write_off_the_event_loop():
    """Every export is one SQLite commit, and a commit is a blocking syscall."""
    off_loop: list[str] = []

    def _witness(name):
        def record(rows):
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                off_loop.append(name)
            return len(rows)
        return record

    with _TelemetryEnv(), \
         patch.object(store, "insert_spans", _witness("spans")), \
         patch.object(store, "insert_metrics", _witness("metrics")), \
         patch.object(store, "insert_logs", _witness("logs")), \
         patch.object(notify, "push"):
        client = _hermetic_client()
        try:
            headers = {"Content-Type": "application/x-protobuf"}
            client.post("/v1/traces", content=_trace_request([{"name": "plan"}]), headers=headers)
            client.post(
                "/v1/metrics",
                content=metrics_request("workhorse.run.heartbeat"),
                headers=headers,
            )
            client.post("/v1/logs", content=_logs_request([{"body": "hello"}]), headers=headers)
        finally:
            client.__exit__(None, None, None)

    assert sorted(off_loop) == ["logs", "metrics", "spans"]


def test_pruning_folds_the_write_ahead_log_back_into_the_database():
    """WAL mode defers the fold to a checkpoint that only runs when a writer finds no reader in the way — and groom writes continuously while the dashboard holds long reads open, which is the one shape where that can starve."""
    with _TelemetryEnv():
        store.insert_spans(otlp.parse_traces(_trace_request([{"name": "plan"}])))
        wal = Path(os.environ["GROOM_DB"] + "-wal")
        assert wal.exists() and wal.stat().st_size > 0, "expected WAL mode to be on"
        store.prune()
        assert wal.stat().st_size == 0


def test_commits_do_not_each_pay_an_fsync():
    """`synchronous=FULL` would cost a disk sync per OTLP export of every live run, to buy durability of the last commits across a power cut — over a table that is explicitly not the record of truth (each run's `events.jsonl` is)."""
    with _TelemetryEnv():
        assert store._connection().execute("PRAGMA synchronous").fetchone()[0] == 1


def test_v1_traces_rejects_garbage_with_400():
    with _TelemetryEnv():
        client = _hermetic_client()
        try:
            body = b"\xff\xfenot protobuf"
            with patch("groom.routes.telemetry.logger.warning") as warning:
                resp = client.post("/v1/traces", content=body)
        finally:
            client.__exit__(None, None, None)
        assert resp.status_code == 400
        warning.assert_called_once()
        args = warning.call_args.args
        assert args[0].startswith("OTLP traces rejected from")
        assert args[-3] == len(body)
        assert args[-2] == "DecodeError"




def test_parse_logs_extracts_identity_node_and_body():
    records = otlp.parse_logs(
        _logs_request([{"body": "picked item 3", "attrs": {"node": "select_item"}}])
    )
    assert len(records) == 1
    got = records[0]
    assert got["run_id"] == "run-1"
    assert got["workflow"] == "okf-builder"
    assert got["body"] == "picked item 3"
    assert got["node"] == "select_item"
    assert got["run_dir"] == "/runs/r1"


def test_severity_is_normalized_to_stdlib_names_not_the_sdk_text():
    """The SDK stamps Python's WARNING with severity_text "WARN"."""
    records = otlp.parse_logs(
        _logs_request([{"severity": 13, "severity_text": "WARN", "body": "careful"}])
    )
    assert records[0]["severity"] == "WARNING"


def test_severity_falls_back_to_text_when_the_number_is_unset():
    records = otlp.parse_logs(
        _logs_request([{"severity": 0, "severity_text": "info", "body": "x"}])
    )
    assert records[0]["severity"] == "INFO"


def test_logs_roundtrip_and_query_filters():
    with _TelemetryEnv():
        store.insert_logs(
            otlp.parse_logs(
                _logs_request(
                    [
                        {
                            "body": "starting",
                            "severity": 9,
                            "ts": 10,
                            "attrs": {
                                "node": "prepare",
                                "workspace.path": "/workspace/api-service",
                                "workspace.vcs": "git",
                                "git.origin": "https://example.com/api-service.git",
                                "git.branch": "main",
                                "git.head": "c" * 40,
                                "workhorse.repositories": "[]",
                            },
                        },
                        {"body": "over budget", "severity": 13, "ts": 11,
                         "attrs": {"node": "select_item"}},
                        {"body": "exploded", "severity": 17, "ts": 12,
                         "attrs": {"node": "select_item"}},
                    ]
                )
            )
        )
        assert len(store.query_logs()) == 3
        starting = next(row for row in store.query_logs() if row["body"] == "starting")
        assert starting["workspace"] == "/workspace/api-service"
        assert starting["vcs"] == "git"
        assert starting["origin"] == "https://example.com/api-service.git"
        assert starting["branch"] == "main"
        assert starting["head"] == "c" * 40
        assert starting["repositories"] == "[]"
        assert {r["body"] for r in store.query_logs(node="select_item")} == {
            "over budget", "exploded"
        }
        assert {r["body"] for r in store.query_logs(level="WARNING")} == {
            "over budget", "exploded"
        }
        assert {r["body"] for r in store.query_logs(level="ERROR")} == {"exploded"}
        assert [r["body"] for r in store.query_logs(contains="budget")] == ["over budget"]
        assert store.query_logs(run="nope") == []


def test_logs_receiver_stores_and_returns_200():
    with _TelemetryEnv():
        client = _hermetic_client()
        try:
            response = client.post(
                "/v1/logs",
                content=_logs_request([{"body": "hi", "attrs": {"node": "prepare"}}]),
                headers={"content-type": "application/x-protobuf"},
            )
            assert response.status_code == 200
            assert [r["body"] for r in store.query_logs()] == ["hi"]
        finally:
            client.__exit__(None, None, None)


def test_detail_loads_metric_history_when_no_script_logs_exist():
    with _TelemetryEnv():
        state.WORKFLOWS.clear()
        state.WATCHING.clear()
        state.HISTORIES.clear()
        state.HISTORY_LOCK = asyncio.Lock()
        state.WORKFLOWS["worker"] = WorkflowContainer(
            container_id="worker", name="worker", run_id="run-1"
        )
        client = _hermetic_client()
        try:
            assert client.post(
                "/v1/traces", content=_trace_request([{"name": "older visit", "start": 1000}]),
                headers={"content-type": "application/x-protobuf"},
            ).status_code == 200
            response = client.post(
                "/v1/metrics",
                content=metrics_request("workhorse.wait.elapsed_s", gauge=True, value=600,
                                         node="review", attrs={"wait_kind": "operator"}),
                headers={"content-type": "application/x-protobuf"},
            )
            assert response.status_code == 200
            detail = client.get("/worker/worker").json()
            assert detail["logs"] == []
            assert any("older visit" in line["body"] for line in detail["history"])
            assert detail["history"][0]["node"] == "review"
            assert "operator" in detail["history"][0]["body"].lower()
            assert "10m" in detail["history"][0]["body"]
        finally:
            client.__exit__(None, None, None)
            state.WORKFLOWS.clear()
            state.WATCHING.clear()
            state.HISTORIES.clear()


def test_committed_telemetry_pushes_watched_history_without_database_reads():
    with _TelemetryEnv():
        state.WORKFLOWS.clear()
        state.WATCHING.clear()
        state.HISTORIES.clear()
        state.HISTORY_LOCK = asyncio.Lock()
        state.WORKFLOWS["worker"] = WorkflowContainer(
            container_id="worker", name="worker", run_id="run-1"
        )
        client = _hermetic_client()
        try:
            with client.websocket_connect("/ws") as socket:
                socket.receive_json()
                socket.send_json({"cmd": "watch", "run_id": "worker"})
                while socket.receive_json()["type"] != "detail":
                    pass
                with patch.object(store, "query_logs", side_effect=AssertionError("polled logs")), \
                     patch.object(store, "detail_spans", side_effect=AssertionError("polled spans")), \
                     patch.object(store, "detail_metrics", side_effect=AssertionError("polled metrics")):
                    response = client.post(
                        "/v1/logs", content=_logs_request([{"body": "arrived now"}]),
                        headers={"content-type": "application/x-protobuf"},
                    )
                    assert response.status_code == 200
                    message = socket.receive_json()
                    assert message["type"] == "detail"
                    assert message["detail"]["logs"][0]["body"] == "arrived now"
                    response = client.post(
                        "/v1/metrics",
                        content=metrics_request("workhorse.node.elapsed_s", gauge=True,
                                                 value=120, node="plan"),
                        headers={"content-type": "application/x-protobuf"},
                    )
                    assert response.status_code == 200
                    message = socket.receive_json()
                    while message["type"] != "detail":
                        message = socket.receive_json()
                    assert any("node elapsed: 2m" in line["body"]
                               for line in message["detail"]["history"])
                    payload = _trace_request([{"name": "plan", "error": True}])
                    for _ in range(2):
                        response = client.post(
                            "/v1/traces", content=payload,
                            headers={"content-type": "application/x-protobuf"},
                        )
                        assert response.status_code == 200
                        message = socket.receive_json()
                        while message["type"] != "detail":
                            message = socket.receive_json()
                        cells = {c["key"]: c["value"] for c in message["detail"]["metrics"]["cells"]}
                        assert cells["spans"] == "1"
                        assert message["detail"]["logs"][0]["body"] == "arrived now"
        finally:
            client.__exit__(None, None, None)
            state.WORKFLOWS.clear()
            state.WATCHING.clear()
            state.HISTORIES.clear()


def test_logs_receiver_rejects_an_undecodable_body():
    with _TelemetryEnv():
        client = _hermetic_client()
        try:
            response = client.post(
                "/v1/logs",
                content=b"not-a-protobuf",
                headers={"content-type": "application/x-protobuf"},
            )
            assert response.status_code == 400
        finally:
            client.__exit__(None, None, None)


def test_logs_expire_on_the_same_window_as_everything_else():
    """Logs used to hold a shorter window of their own, because they are one row per line rather than one per node visit and a few chatty week-long runs would dominate the file."""
    with _TelemetryEnv():
        now = 100 * 86400
        store.insert_logs(otlp.parse_logs(_logs_request([{"body": "old", "ts": now - 60 * 86400}])))
        store.insert_logs(otlp.parse_logs(_logs_request([{"body": "new", "ts": now - 3600}])))
        store.prune(retention_days=30, now=now, archived={"run-1"})
        assert [r["body"] for r in store.query_logs()] == ["new"]


def test_a_closed_connection_heals_on_the_next_write():
    """The handle is disposable and the file is not."""
    with _TelemetryEnv():
        store.insert_spans(otlp.parse_traces(_trace_request([{"name": "first"}])))
        store._connection().close()  # noqa: SLF001 - simulating the failure under test
        store.insert_spans(otlp.parse_traces(_trace_request([{"name": "second"}])))
        assert {row["name"] for row in store.query_spans()} == {"first", "second"}
        assert store.health().reopens == 1


def test_a_pinned_read_snapshot_does_not_wedge_writes():
    """The incident itself, with no mocks."""
    with _TelemetryEnv():
        store.insert_spans(otlp.parse_traces(_trace_request([{"name": "before"}])))
        store.query_spans()
        assert store._connection().in_transaction is False  # noqa: SLF001 - the invariant

        outside = sqlite3.connect(store.db_path())
        try:
            outside.execute(
                "INSERT INTO metrics (run_id, name, ts, value, attrs_json)"
                " VALUES ('run-other', 'other.count', 1.0, 1.0, '{}')"
            )
            outside.commit()
        finally:
            outside.close()

        store.insert_metrics(otlp.parse_metrics(metrics_request("heartbeat")))
        names = {
            row["name"]
            for row in store._connection().execute("SELECT name FROM metrics")  # noqa: SLF001
        }
        assert {"other.count", "heartbeat"} <= names


def test_a_failed_write_leaves_no_open_transaction():
    """A write that raises mid-transaction is the thing that used to strand one."""
    with _TelemetryEnv():
        try:
            with store.STORE.writing() as conn:
                conn.execute(
                    "INSERT INTO metrics (run_id, name, ts, value, attrs_json)"
                    " VALUES ('run-1', 'doomed', 1.0, 1.0, '{}')"
                )
                raise RuntimeError("boom")
        except RuntimeError:
            pass
        assert store._connection().in_transaction is False  # noqa: SLF001 - the invariant
        store.insert_metrics(otlp.parse_metrics(metrics_request("after")))
        outside = sqlite3.connect(store.db_path())
        try:
            names = {row[0] for row in outside.execute("SELECT name FROM metrics")}
        finally:
            outside.close()
        assert names == {"after"}


def test_writes_and_reads_interleave_across_threads():
    """`check_same_thread=False` buys memory safety and nothing at the transaction level: the receivers write from `asyncio.to_thread` workers while the event loop reads inline, and one connection has exactly one transaction."""
    with _TelemetryEnv():
        import threading

        errors: list[BaseException] = []

        def writer(index: int) -> None:
            try:
                for i in range(10):
                    store.insert_logs(
                        otlp.parse_logs(_logs_request([{"body": f"{index}-{i}"}]))
                    )
            except BaseException as exc:  # noqa: BLE001 - reported, not swallowed
                errors.append(exc)

        threads = [threading.Thread(target=writer, args=(n,)) for n in range(4)]
        for thread in threads:
            thread.start()
        while any(thread.is_alive() for thread in threads):
            store.query_logs()
        for thread in threads:
            thread.join()

        assert errors == []
        assert len(store.query_logs(limit=1000)) == 40


def test_reopen_is_rate_limited():
    """One reopen fixes a wedged connection; a second one straight after means the file is the problem, which reopening will not fix and thrashing will obscure."""
    with _TelemetryEnv():
        clock = iter([0.0, 1.0, 2.0, 3.0])
        holder = store._Store(monotonic=lambda: next(clock))  # noqa: SLF001 - the unit under test
        try:
            holder.recycle(sqlite3.OperationalError("database is locked"), "insert_spans")
            assert holder.health().reopens == 1
            try:
                holder.recycle(sqlite3.OperationalError("still locked"), "insert_spans")
            except sqlite3.OperationalError:
                pass
            else:
                raise AssertionError("a second reopen inside the cooldown must raise")
            health = holder.health()
            assert health.reopens == 1
            assert health.failures == 2
            assert health.ok is False
        finally:
            holder.reset()


def test_a_blocked_checkpoint_is_reported_and_never_poisons():
    """`busy == 1` is SQLite's only word for "a reader was in the way and I left the WAL alone" — and it arrives in a result row, which is easy to discard and then wonder for weeks why a 293 MB database carries a 376 MB WAL."""
    with _TelemetryEnv():
        store.insert_spans(otlp.parse_traces(_trace_request([{"name": "kept"}])))
        reader = sqlite3.connect(store.db_path())
        try:
            reader.execute("BEGIN")
            reader.execute("SELECT COUNT(*) FROM spans").fetchall()
            store.checkpoint()
            assert store.health().last_checkpoint_busy == 1
        finally:
            reader.close()
        store.insert_spans(otlp.parse_traces(_trace_request([{"name": "later"}])))
        assert len(store.query_spans()) == 2


def test_the_receivers_answer_503_when_the_store_is_unavailable():
    """A 500 says "your batch was malformed or I am broken"; a 503 with Retry-After says "come back in five seconds", which is the true statement and the one that stops the receiver from running alerts off rows it did not store."""
    payloads = {
        "/v1/traces": ("insert_spans", _trace_request([{"name": "node"}])),
        "/v1/metrics": ("insert_metrics", metrics_request("heartbeat")),
        "/v1/logs": ("insert_logs", _logs_request([{"body": "hello"}])),
    }
    with _TelemetryEnv():
        client = _hermetic_client()
        try:
            for route, (writer, body) in payloads.items():
                with patch.object(
                    store, writer, side_effect=sqlite3.OperationalError("database is locked")
                ):
                    response = client.post(route, content=body)
                assert response.status_code == 503, route
                assert response.headers["Retry-After"] == "5", route
                assert client.post(route, content=body).status_code == 200, route
        finally:
            client.__exit__(None, None, None)


def test_store_health_rides_the_state_payload():
    """13 hours of dropped telemetry produced a healthy-looking dashboard, because every read route answered 200 off a store that had stopped accepting writes."""
    with _TelemetryEnv():
        store.insert_spans(otlp.parse_traces(_trace_request([{"name": "first"}])))
        store._connection().close()  # noqa: SLF001 - simulating the failure under test
        store.insert_spans(otlp.parse_traces(_trace_request([{"name": "second"}])))

        health = projection.state_message([])["store"]
        assert health["reopens"] == 1
        assert health["last_error"]
        assert health["ok"] is True
        assert health["path"] == str(store.db_path())


def test_cli_status_asks_the_running_server_over_http(capsys):
    """``groom status`` GETs ``/api/live`` from the serve URL — liveness exists only in the server's memory, so there is no file to fall back to."""
    with _TelemetryEnv():
        client = _hermetic_client()
        try:
            client.post(
                "/v1/metrics",
                content=metrics_request(
                    "workhorse.run.heartbeat",
                    node="impl",
                    run_dir="/home/me/repo/.agents/runs/okf-1",
                ),
                headers={"Content-Type": "application/x-protobuf"},
            )

            def fake_urlopen(url, timeout=0.0):
                prefix = "http://127.0.0.1:8787"
                assert url.startswith(prefix + "/api/live")
                return io.BytesIO(client.get(url[len(prefix):]).content)

            with patch("urllib.request.urlopen", fake_urlopen):
                cli.status(as_json=True)
        finally:
            client.__exit__(None, None, None)
        rows = json.loads(capsys.readouterr().out)
        assert rows[0]["run_id"] == "run-1"
        assert rows[0]["node"] == "impl"


def test_cli_status_prints_the_control_command_for_each_run():
    """The human-readable status names the next step: ``workhorse-<workflow> control --run <run_dir> status``."""
    now = 1_000.0
    base = {
        "run_id": "okf-1",
        "node": "impl",
        "node_elapsed_s": 5.0,
        "turn_active": False,
        "turn_idle_s": 0.0,
        "gas": None,
        "last_beat_ts": now - 1,
        "pid": 4242,
        "status": "alive",
    }
    full = _format_status(
        [{**base, "workflow": "research", "run_dir": "/home/me/repo/.agents/runs/okf-1"}],
        now,
    )
    assert (
        "  control : workhorse-research control --run /home/me/repo/.agents/runs/okf-1 status"
        in full
    )
    assert "run_dir : /home/me/repo/.agents/runs/okf-1" in full
    no_dir = _format_status([{**base, "workflow": "research", "run_dir": ""}], now)
    assert "control :" not in no_dir
    no_workflow = _format_status(
        [{**base, "workflow": "", "run_dir": "/home/me/repo/.agents/runs/okf-1"}], now
    )
    assert "control :" not in no_workflow


def _status_row(**overrides):
    return {
        "run_id": "okf-1", "workflow": "research", "run_dir": "", "node": "impl", "node_elapsed_s": 5.0,
        "turn_active": False, "turn_idle_s": 0.0, "gas": None, "last_beat_ts": 999.0,
        "pid": 4242, "status": "alive", **overrides,
    }


def test_status_of_one_run_prints_its_pid_and_the_signal_that_interrupts_it():
    one = _format_status([_status_row()], 1000.0, detail=True)
    assert "  pid     : 4242" in one
    assert "  stop    : kill -INT 4242" in one
    assert "kill -INT" not in _format_status([_status_row()], 1000.0)


def test_status_of_a_dead_run_whose_process_survives_names_the_kill():
    survivor = _format_status([_status_row(status="dead", pid=os.getpid(), last_beat_ts=100.0)], 1000.0)
    assert f"kill -9 {os.getpid()}" in survivor
    gone = subprocess.Popen([sys.executable, "-c", ""])
    gone.wait()
    assert "kill -9" not in _format_status([_status_row(status="dead", pid=gone.pid, last_beat_ts=100.0)], 1000.0)


def test_status_reads_the_interrupted_ending_of_a_run():
    text = _format_status([_status_row(status="interrupted")], 1000.0)
    assert "status  : interrupted" in text


def test_cli_status_without_a_server_exits_with_guidance(capsys, monkeypatch):
    monkeypatch.setenv("GROOM_URL", "http://127.0.0.1:1")
    try:
        cli.status()
    except SystemExit as exc:
        assert exc.code == 1
    else:  # pragma: no cover - the assertion the test exists for
        raise AssertionError("status() must exit non-zero with no server to ask")
    err = capsys.readouterr().err
    assert "groom serve is not reachable" in err
    assert "http://127.0.0.1:1" in err


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))


def test_a_second_park_with_identical_gate_text_and_a_new_wait_id_fires_blocked() -> None:
    with _TelemetryEnv():
        now = 1000.0

        def beat(wait_id: str | None) -> bytes:
            attrs = (
                {
                    "wait_kind": "operator",
                    "gate_path": "docs/BLOCKED.md",
                    "gate_question": "Proceed?",
                    "wait_id": wait_id,
                }
                if wait_id is not None
                else None
            )
            return metrics_request(
                "workhorse.run.heartbeat",
                value=1,
                node="resume",
                attrs=attrs,
            )

        fired = alerts.ingest_metrics(otlp.parse_metrics(beat("1")), now=now)
        assert [alert.rule for alert in fired] == ["BLOCKED"]
        fired = alerts.ingest_metrics(otlp.parse_metrics(beat("1")), now=now + 10)
        assert fired == []

        fired = alerts.ingest_metrics(otlp.parse_metrics(beat("2")), now=now + 20)
        assert [alert.rule for alert in fired] == ["BLOCKED"]

        alerts.ingest_metrics(otlp.parse_metrics(beat(None)), now=now + 30)
        assert state.RUNS["run-1"].wait_kind == ""

        fired = alerts.ingest_metrics(otlp.parse_metrics(beat("3")), now=now + 40)
        run = state.RUNS["run-1"]
        assert [alert.rule for alert in fired] == ["BLOCKED"]
        assert run.wait_kind == "operator"
        assert run.wait_gate_question == "Proceed?"
