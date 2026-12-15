"""Each message states the run as it is when the message is sent."""
from __future__ import annotations

import http.server
import queue
import threading
from collections.abc import Iterator

import pytest
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
)

from workhorse import otel

WAIT_S = 10.0
MAX_BATCHES = 100
NODE_ACTIVE = "workhorse.node.active"
Batch = list[tuple[str, dict[str, str], float]]


def _levels(body: bytes) -> Batch:
    request = ExportMetricsServiceRequest()
    request.ParseFromString(body)
    return [
        (metric.name, {a.key: a.value.string_value for a in point.attributes}, point.as_int)
        for resource in request.resource_metrics
        for scope in resource.scope_metrics
        for metric in scope.metrics
        for point in metric.gauge.data_points
    ]


@pytest.fixture
def collector() -> Iterator[tuple[str, queue.Queue[Batch]]]:
    batches: queue.Queue[Batch] = queue.Queue()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/v1/metrics":
                batches.put(_levels(body))
            self.send_response(200)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", batches
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _until(batches: queue.Queue[Batch], name: str, attrs: dict[str, str], value: float) -> Batch:
    for _ in range(MAX_BATCHES):
        batch = batches.get(timeout=WAIT_S)
        names = [sent for sent, _, _ in batch]
        assert len(names) == len(set(names)), batch
        if (name, attrs, value) in batch:
            return batch
    raise AssertionError(f"{name} {attrs} never read {value} in {MAX_BATCHES} batches")


@pytest.mark.filterwarnings("ignore:.LoggingHandler.:DeprecationWarning")
def test_each_message_states_one_current_value_per_name(collector: tuple[str, queue.Queue[Batch]]) -> None:
    endpoint, batches = collector
    host = otel.TelemetryHost(settings=otel.OtelSettings(
        forced=True, endpoint=endpoint, heartbeat_every_s=0.05, metric_export_every_s=0.05
    ))
    host.start_run("coder", "run-1")
    try:
        host.active.gas_level(40, 100)
        host.active.state_start("build", 1)
        host.active.turn_start("build", None, None, 60.0)
        for activity in ("writing", "testing", "writing"):
            host.active.set_labels({"activity": activity})
            where = {"node": "build", "activity": activity}
            _until(batches, NODE_ACTIVE, where, 1)
            _until(batches, "workhorse.turn.active", where, 1)
        host.active.turn_end()
        host.active.state_end("build", 1)
        _until(batches, NODE_ACTIVE, {"node": ""}, 0)
        batch = _until(batches, "workhorse.turn.active", {"node": ""}, 0)
        assert ("workhorse.gas", {}, 40) in batch
        assert ("workhorse.gas.capacity", {}, 100) in batch
    finally:
        host.end_run("terminal")
