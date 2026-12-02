"""A real headless run, signalled, reads the same state in `groom status` and in the web rows."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from typing import Any
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from groom import alerts, app as groom_app, cli, otlp, projection, state
from groom.status import DEAD_AFTER_S

_RUN = """
import os, sys, time
from pathlib import Path
from workhorse import otel
from workhorse.pyflow.registry import Registry
from workhorse.pyflow.run import RunInvocation, run_pyflow
from workhorse.pyflow.transitions import Done, Transition
from workhorse.pyflow.workflow import Workflow

runs = Path(sys.argv[1])

class Sleeper(Workflow):
    def start(self) -> Transition:
        print("READY", flush=True)
        time.sleep(120)
        return Done(None)

class Here(Registry):
    def directory(self) -> Path:
        return runs

registry = Here("sleeper")
registry.add_flows(main=Sleeper)
registry.entry = Sleeper
run_pyflow(RunInvocation(registry=registry, runs_dir=runs, run_id="t",
                         telemetry=otel.TelemetryHost(otel.OtelSettings.from_env(os.environ))))
"""


class _Collector:
    def __init__(self) -> None:
        self.traces: list[bytes] = []
        self.metrics: list[bytes] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if self.path.endswith("/traces"):
                    outer.traces.append(body)
                elif self.path.endswith("/metrics"):
                    outer.metrics.append(body)
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, format: str, *args: Any) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def _launch(tmp_path: Path, collector: _Collector) -> subprocess.Popen[str]:
    runs = tmp_path / "runs"
    runs.mkdir()
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_CURRENT_TEST"}
    env.update(
        WORKHORSE_OTEL="1",
        OTEL_EXPORTER_OTLP_ENDPOINT=collector.endpoint,
        OTEL_EXPORTER_OTLP_COMPRESSION="none",
        WORKHORSE_OTEL_HEARTBEAT_S="0.2",
    )
    run = subprocess.Popen(
        [sys.executable, "-c", _RUN, str(runs)],
        stdout=subprocess.PIPE, text=True, cwd=tmp_path, env=env, start_new_session=True,
    )
    assert run.stdout is not None
    assert next(line for line in run.stdout if line.startswith("READY"))
    return run


def _beats(collector: _Collector) -> int:
    return sum(1 for body in collector.metrics if otlp.parse_metrics(body))


def _wait_for(check, seconds: float = 20.0) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.1)
    raise AssertionError("the run did not report in time")


def _ingest(collector: _Collector) -> None:
    state.WORKFLOWS.clear()
    state.RUNS.clear()
    for body in collector.traces:
        alerts.ingest_spans(otlp.parse_traces(body))
    for body in collector.metrics:
        alerts.ingest_metrics(otlp.parse_metrics(body))
    for run in state.RUNS.values():
        groom_app._sync_native_row(run)


def _row(now: float) -> dict:
    rows = projection.fleet_rows(list(state.WORKFLOWS.values()), now=now)
    assert len(rows) == 1
    return rows[0]


@pytest.fixture
def collector():
    found = _Collector()
    yield found
    found.stop()


def test_a_headless_run_sent_kill_int_reads_interrupted_in_status_and_the_web_rows(tmp_path, collector):
    run = _launch(tmp_path, collector)
    try:
        _wait_for(lambda: _beats(collector) >= 2)
        os.kill(run.pid, signal.SIGINT)
        run.wait(timeout=60)
    finally:
        if run.poll() is None:
            run.kill()
            run.wait()
        if run.stdout is not None:
            run.stdout.close()
    _wait_for(lambda: any(otlp.parse_traces(body) for body in collector.traces))
    _ingest(collector)
    now = time.time()
    status_text = cli._format_status(alerts.live_status(now=now), now)
    assert "interrupted" in status_text
    assert _row(now)["status"] == "interrupted"
    assert _row(now)["status_label"] == "interrupted"


def test_a_headless_run_sent_kill_9_reads_dead_after_sixty_seconds_of_silence(tmp_path, collector):
    run = _launch(tmp_path, collector)
    try:
        _wait_for(lambda: _beats(collector) >= 2)
        os.kill(run.pid, signal.SIGKILL)
        run.wait(timeout=30)
    finally:
        if run.poll() is None:
            run.kill()
            run.wait()
        if run.stdout is not None:
            run.stdout.close()
    _ingest(collector)
    last_beat = max(tel.last_beat_ts for tel in state.RUNS.values())
    just_after = last_beat + 5
    assert _row(just_after)["status"] == "alive"
    assert "running" in cli._format_status(alerts.live_status(now=just_after), just_after)
    silent = last_beat + DEAD_AFTER_S + 1
    assert _row(silent)["status"] == "dead"
    assert "dead" in cli._format_status(alerts.live_status(now=silent), silent)
