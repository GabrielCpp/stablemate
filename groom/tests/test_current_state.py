"""What groom shows when one message holds both past events and the current state."""
from __future__ import annotations

from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
)

from groom import alerts, otlp, state

NOW = 1_700_000_000.0


def _receive(levels: list[tuple[str, int, dict[str, str]]], beats: list[tuple[str, dict[str, str]]]) -> None:
    request = ExportMetricsServiceRequest()
    resource = request.resource_metrics.add()
    resource.resource.attributes.add(key="run_id").value.string_value = "R1"
    metrics = resource.scope_metrics.add().metrics
    points = [(metrics.add(name=name).gauge.data_points.add(as_int=value), attrs) for name, value, attrs in levels]
    points += [(metrics.add(name=name).sum.data_points.add(as_int=1), attrs) for name, attrs in beats]
    for point, attrs in points:
        point.time_unix_nano = int(NOW * 1e9)
        for key, text in attrs.items():
            point.attributes.add(key=key).value.string_value = text
    alerts.ingest_metrics(otlp.parse_metrics(request.SerializeToString()), NOW)


def test_the_current_step_wins_over_a_beat_of_the_step_before() -> None:
    before = {"node": "plan", "activity": "planning"}
    _receive(
        [("workhorse.node.active", 1, {"node": "build", "activity": "building"})],
        [("workhorse.run.heartbeat", before), ("workhorse.turn.heartbeat", before)],
    )

    run = state.RUNS["R1"]
    assert (run.current_node, run.activity) == ("build", "building")


def test_a_run_between_two_steps_shows_no_step() -> None:
    _receive([("workhorse.node.active", 1, {"node": "plan"})], [])
    _receive([("workhorse.node.active", 0, {"node": ""})], [])

    assert state.RUNS["R1"].current_node == ""
