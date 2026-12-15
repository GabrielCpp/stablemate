"""What the metric stream sends for a step the run has left."""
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
Batch = dict[str, float]


def _active_nodes(body: bytes) -> Batch:
    request = ExportMetricsServiceRequest()
    request.ParseFromString(body)
    return {
        next(a.value.string_value for a in point.attributes if a.key == "node"): point.as_int
        for resource in request.resource_metrics
        for scope in resource.scope_metrics
        for metric in scope.metrics
        if metric.name == "workhorse.node.active"
        for point in metric.gauge.data_points
    }


@pytest.fixture
def collector() -> Iterator[tuple[str, queue.Queue[Batch]]]:
    batches: queue.Queue[Batch] = queue.Queue()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/v1/metrics":
                batches.put(_active_nodes(body))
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


def _until(batches: queue.Queue[Batch], node: str, value: float) -> Batch:
    while True:
        batch = batches.get(timeout=WAIT_S)
        if batch.get(node) == value:
            return batch


@pytest.mark.filterwarnings("ignore:.LoggingHandler.:DeprecationWarning")
def test_a_closed_step_is_sent_once_and_never_again(collector: tuple[str, queue.Queue[Batch]]) -> None:
    endpoint, batches = collector
    host = otel.TelemetryHost(settings=otel.OtelSettings(
        forced=True, endpoint=endpoint, heartbeat_every_s=0.05, metric_export_every_s=0.05
    ))
    host.start_run("coder", "run-1")
    try:
        host.active.state_start("plan", 1)
        _until(batches, "plan", 1)
        host.active.state_end("plan", 1)
        host.active.state_start("build", 2)
        _until(batches, "plan", 0)
        assert _until(batches, "build", 1) == {"build": 1}
    finally:
        host.end_run("terminal")
