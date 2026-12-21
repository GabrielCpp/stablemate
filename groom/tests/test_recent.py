"""Tests for :func:`groom.cli_recent.recent` and :func:`groom.store.recent_runs`."""

from __future__ import annotations

import io
import json
import os
import re
import sys
import tempfile
import time
from contextlib import contextmanager, redirect_stdout
from pathlib import Path

import pytest

from groom import alerts, projection, state, store
from groom.cli_recent import recent
from groom.store import recent_runs


DAY = 86400.0


@contextmanager
def _temp_db():
    """A throwaway ``$GROOM_DB`` so each test owns a fresh schema."""
    tmp = tempfile.TemporaryDirectory()
    prev = os.environ.get("GROOM_DB")
    os.environ["GROOM_DB"] = str(Path(tmp.name) / "groom.db")
    store.reset()
    try:
        yield
    finally:
        store.reset()
        if prev is None:
            os.environ.pop("GROOM_DB", None)
        else:
            os.environ["GROOM_DB"] = prev
        tmp.cleanup()


def _span(run_id: str, *, ts: float, workflow: str = "okf-builder", name: str = "investigate", attrs: dict | None = None) -> dict:
    """A minimal span the store will accept."""
    return {
        "span_id": f"sp_{run_id}_{ts}",
        "trace_id": "tr_a",
        "parent_id": "",
        "run_id": run_id,
        "workflow": workflow,
        "repo": "",
        "branch": "",
        "node": "investigate",
        "name": name,
        "run_dir": "",
        "start_ts": ts,
        "end_ts": ts + 0.5,
        "status": "UNSET",
        "attrs": attrs or {},
    }


def _metric(run_id: str, *, ts: float) -> dict:
    return {
        "run_id": run_id,
        "name": "workhorse.turn.elapsed_s",
        "ts": ts,
        "value": 1.0,
        "attrs": {},
    }


def _heartbeat(run_id: str, *, ts: float) -> dict:
    return {"run_id": run_id, "name": "workhorse.run.heartbeat", "ts": ts, "value": 1.0, "attrs": {}}


def _capture_recent(**kwargs) -> str:
    """Run :func:`recent` with stdout captured; return the printed text."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        recent(**kwargs)
    return buf.getvalue()


def test_recent_runs_orders_by_merged_span_and_metric_recency() -> None:
    """Two runs that emitted a span at the same minute but metrics at different minutes: the one whose metrics are fresher wins."""
    with _temp_db():
        now = 100 * DAY
        store.insert_spans([_span("alpha", ts=now - 100), _span("beta", ts=now - 50)])
        store.insert_metrics(
            [
                _metric(
                    "alpha", ts=now
                ),
                _metric("beta", ts=now - 200),
            ]
        )
        rows = recent_runs(limit=10)
        assert [row.run_id for row in rows] == ["alpha", "beta"], (
            "alpha has the most recent heartbeats, beta has the most recent spans;"
            " merged ranking must put alpha first because metrics dominate liveness"
        )


def test_recent_runs_limit_is_enforced_post_merge() -> None:
    """``limit`` lands after the metrics merge, not after the spans scan — the screening pass widens because a run dead by its last span but live by its last heartbeat still belongs in the top N."""
    with _temp_db():
        now = 100 * DAY
        for i in range(20):
            store.insert_spans([_span(f"run_{i:02d}", ts=now - i * 100)])
        store.insert_metrics([_metric("run_05", ts=now + 1000)])
        rows = recent_runs(limit=5)
        assert "run_05" in {row.run_id for row in rows}, (
            "the metrics-fresh run must survive the -n 5 cut; "
            "got runs: " + ",".join(row.run_id for row in rows)
        )


def test_recent_runs_filters_by_workflow() -> None:
    """``workflow=`` lands at SQL level on the spans scan, not in Python filtering after the merge — the metrics lookup is bounded to the spans-seen runs, so a wide Python-level filter would still pull every metric row."""
    with _temp_db():
        now = 100 * DAY
        store.insert_spans(
            [
                _span("a1", ts=now, workflow="okf-builder"),
                _span("a2", ts=now, workflow="okf-builder"),
                _span("b1", ts=now, workflow="coder"),
                _span("b2", ts=now, workflow="coder"),
            ]
        )
        okf = {row.run_id for row in recent_runs(workflow="okf-builder", limit=10)}
        coder = {row.run_id for row in recent_runs(workflow="coder", limit=10)}
        assert okf == {"a1", "a2"}
        assert coder == {"b1", "b2"}


def test_recent_runs_zero_limit_returns_every_run() -> None:
    """``limit=0`` is the operator's "everything sorted by recency" — used here for archival sweeps where top N is not the question."""
    with _temp_db():
        now = 100 * DAY
        for i in range(10):
            store.insert_spans([_span(f"r{i:02d}", ts=now - i * 100)])
        rows = recent_runs(limit=0)
        assert len(rows) == 10


def test_recent_runs_metadata_round_trips() -> None:
    """Workflow comes from the spans table at the group-by level — the helper doesn't reach for ``run_bounds`` to fill it, the SQL does."""
    with _temp_db():
        now = 100 * DAY
        store.insert_spans([_span("c1", ts=now, workflow="groom")])
        rows = recent_runs(limit=10)
        assert len(rows) == 1
        assert rows[0].workflow == "groom"
        assert rows[0].spans == 1


def test_recent_cli_reads_running_from_the_metric_heartbeat_not_span_close() -> None:
    """A run with a fresh heartbeat reads running however old its last span is."""
    with _temp_db():
        now = time.time()
        store.insert_spans([_span("busy", ts=now - 1800)])
        store.insert_metrics([_metric("busy", ts=now - 30)])

        out = _capture_recent(limit=5)
        assert "busy" in out
        assert " running " in out, f"expected ' running ' column marker; got:\n{out}"


def test_recent_cli_reads_dead_for_a_run_silent_past_the_window() -> None:
    """The counterpart: a run with no ending whose last record is past the window is dead."""
    with _temp_db():
        now = time.time()
        store.insert_spans([_span("yesterday", ts=now - 86400)])
        store.insert_metrics([_metric("yesterday", ts=now - 86400)])

        out = _capture_recent(limit=5)
        assert "yesterday" in out
        assert " dead " in out, f"expected ' dead ' marker; got:\n{out}"


def test_recent_cli_reads_done_once_its_run_span_closes_with_a_terminal() -> None:
    """An ended run is done, however fresh its last span, which is the rule the dashboard shows."""
    with _temp_db():
        now = time.time()
        store.insert_spans([_span("ended", ts=now - 60), _span("ended", ts=now - 30, name="run:coder", attrs={"workhorse.terminal": "terminal"})])

        (row,) = json.loads(_capture_recent(limit=5, as_json=True))
        assert row["status"] == "done"


def test_recent_cli_keeps_a_run_alive_when_telemetry_outlives_its_run_span() -> None:
    """A resumed run reuses its run id, so telemetry newer than the old ``run:*`` span is a new session that is alive."""
    with _temp_db():
        now = time.time()
        store.insert_spans([_span("resumed", ts=now - 600, name="run:coder")])
        store.insert_metrics([_metric("resumed", ts=now - 30)])

        (row,) = json.loads(_capture_recent(limit=5, as_json=True))
        assert row["status"] == "alive"


def test_recent_cli_workflow_filter_appears_in_empty_message() -> None:
    """When the workflow filter excludes every run, the empty-path print surfaces the filter — an empty ``recent --workflow foo`` should be diagnosable from the output alone, not by re-running it."""
    with _temp_db():
        store.insert_spans([_span("only", ts=100.0, workflow="okf-builder")])
        out = _capture_recent(limit=5, workflow="coder")
        assert "workflow filter" in out
        assert "'coder'" in out


def test_recent_cli_json_has_status_ts_and_workflow() -> None:
    """``--json`` is the machine-readable surface; the loads()ed shape is what a dashboard or alert tool would key on."""
    with _temp_db():
        store.insert_spans([_span("live", ts=1_000_000_000.0, workflow="okf-builder")])
        out = _capture_recent(limit=5, as_json=True)
        rows = json.loads(out)
        assert len(rows) == 1
        row = rows[0]
        assert set(row.keys()) >= {"run", "workflow", "last_seen", "status", "spans"}
        assert row["run"] == "live"
        assert row["workflow"] == "okf-builder"
        assert row["status"] == "dead"


def test_recent_cli_empty_db_prints_diagnostic() -> None:
    """An empty DB gets an actionable message rather than a silent no-rows silence — the operator wants to know the path is wired, not that the answer is ``nothing``."""
    with _temp_db():
        out = _capture_recent(limit=5)
        assert "no runs found in" in out
        assert "groom.db" in out


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))


def _run(run_id: str, *, ts: float, terminal: str, cause: str = "", error_class: str = "") -> list[dict]:
    """A finished run: one working span and a closed root span carrying the terminal and what the run recorded of it."""
    root = _span(run_id, ts=ts + 1, name="run:coder")
    root["span_id"] = f"root_{run_id}"
    root["attrs"] = {"workhorse.terminal": terminal}
    if cause:
        root["attrs"]["interrupt.cause"] = cause
    if error_class:
        root["attrs"]["error.class"] = error_class
    return [_span(run_id, ts=ts), root]


def _endings(**kwargs) -> dict[str, str]:
    rows = json.loads(_capture_recent(limit=0, as_json=True, **kwargs))
    return {row["run"]: row["ending"] for row in rows}


def _column(out: str, run_id: str) -> str:
    line = next(line for line in out.splitlines() if line.startswith(run_id))
    return re.sub(r"^.*?\d{4}-\d\d-\d\d \d\d:\d\d\s+\d+\s+", "", line).strip()


def test_recent_cli_prints_each_runs_ending_in_words() -> None:
    with _temp_db():
        now = time.time() - 3600
        store.insert_spans(
            _run("won", ts=now, terminal="terminal")
            + _run("lost", ts=now, terminal="fail", error_class="ValueError")
            + _run("broke", ts=now, terminal="aborted", error_class="OSError")
            + _run("ctrlc", ts=now, terminal="interrupted", cause="ctrl-c")
            + _run("killed", ts=now, terminal="interrupted", cause="SIGTERM")
            + _run("stopped", ts=now, terminal="interrupted", cause="stop command")
            + _run("old", ts=now, terminal="interrupted", cause="KeyboardInterrupt")
        )
        out = _capture_recent(limit=0)
    assert "ending" in out.splitlines()[0]
    assert {run: _column(out, run) for run in ("won", "lost", "broke", "ctrlc", "killed", "stopped", "old")} == {
        "won": "success",
        "lost": "failed",
        "broke": "crashed: OSError",
        "ctrlc": "interrupted: Ctrl-C",
        "killed": "interrupted: killed (SIGTERM)",
        "stopped": "interrupted: stop command",
        "old": "interrupted",
    }


def test_recent_cli_json_carries_the_ending_name_and_the_cause() -> None:
    with _temp_db():
        now = time.time() - 3600
        store.insert_spans(_run("killed", ts=now, terminal="interrupted", cause="SIGTERM") + _run("won", ts=now, terminal="terminal"))
        rows = {row["run"]: row for row in json.loads(_capture_recent(limit=0, as_json=True))}
    assert (rows["killed"]["ending"], rows["killed"]["cause"]) == ("interrupted", "SIGTERM")
    assert (rows["won"]["ending"], rows["won"]["cause"]) == ("success", "")


def test_recent_cli_says_how_long_a_run_with_no_ending_has_been_silent() -> None:
    with _temp_db():
        now = time.time()
        store.insert_spans([_span("lost", ts=now - 7200)])
        out = _capture_recent(limit=0)
        rows = json.loads(_capture_recent(limit=0, as_json=True))
    assert "no ending, silent 2.0h" in out
    assert rows[0]["ending"] == "none"


def test_recent_cli_prints_a_dash_for_a_run_that_is_alive() -> None:
    with _temp_db():
        now = time.time()
        store.insert_spans([_span("busy", ts=now - 1800)])
        store.insert_metrics([_metric("busy", ts=now - 30)])
        out = _capture_recent(limit=0)
        rows = json.loads(_capture_recent(limit=0, as_json=True))
    assert _column(out, "busy") == "-"
    assert (rows[0]["ending"], rows[0]["cause"]) == ("", "")


def test_recent_cli_ending_filter_keeps_only_that_ending_before_the_limit() -> None:
    with _temp_db():
        now = time.time() - 3600
        store.insert_spans(
            _run("a", ts=now, terminal="interrupted", cause="ctrl-c")
            + _run("b", ts=now - 10, terminal="terminal")
            + _run("c", ts=now - 20, terminal="terminal")
            + _run("d", ts=now - 30, terminal="interrupted", cause="SIGTERM")
        )
        shown = json.loads(_capture_recent(limit=2, as_json=True, ending="interrupted"))
        lost = _endings(ending="none")
    assert [row["run"] for row in shown] == ["a", "d"]
    assert lost == {}


def test_recent_cli_ending_filter_none_lists_the_silent_runs() -> None:
    with _temp_db():
        now = time.time()
        store.insert_spans([_span("lost", ts=now - 7200)] + _run("won", ts=now - 3600, terminal="terminal"))
        shown = _endings(ending="none")
    assert shown == {"lost": "none"}


def test_recent_cli_refuses_an_ending_it_does_not_know(capsys: pytest.CaptureFixture[str]) -> None:
    with _temp_db(), pytest.raises(SystemExit) as stopped:
        recent(ending="exploded")
    assert stopped.value.code == 2
    assert "gave-up" in capsys.readouterr().err


def test_recent_command_passes_the_ending_option_through(monkeypatch: pytest.MonkeyPatch) -> None:
    from groom import cli, cli_recent

    seen: dict[str, object] = {}
    monkeypatch.setattr(cli_recent, "recent", lambda **kwargs: seen.update(kwargs))
    cli.main(["recent", "--ending", "interrupted"])
    assert seen["ending"] == "interrupted"


def test_a_heartbeat_keeps_a_quiet_run_alive_in_recent_and_the_projection_until_it_is_61_s_old(monkeypatch: pytest.MonkeyPatch) -> None:
    """The store holds the latest heartbeat of a run, so a run whose last span is ten minutes old reads the same state in every view."""
    clock = 5_000_000.0
    with _temp_db():
        state.RUNS.clear()
        try:
            store.insert_spans([_span("quiet", ts=clock - 600)])
            beat = [_heartbeat("quiet", ts=clock - 5)]
            store.insert_metrics(beat)
            alerts.ingest_metrics(beat, now=clock - 5)

            def read(at: float) -> tuple[str, str]:
                monkeypatch.setattr(time, "time", lambda: at)
                (row,) = json.loads(_capture_recent(limit=5, as_json=True))
                return row["status"], projection.status_of(None, state.RUNS["quiet"], at).value

            assert read(clock) == ("alive", "alive")
            assert read(clock - 5 + 61) == ("dead", "dead")
        finally:
            state.RUNS.clear()
