"""Which metric samples the store keeps when a run restates its state every few seconds."""
from __future__ import annotations

from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
)

from groom import otlp, store

ACTIVE = "workhorse.node.active"
REFUELS = "workhorse.gas.refuels"


def _send(run: str, ts: float, levels: dict[str, int], refuels: int = 0) -> None:
    request = ExportMetricsServiceRequest()
    resource = request.resource_metrics.add()
    resource.resource.attributes.add(key="run_id").value.string_value = run
    metrics = resource.scope_metrics.add().metrics
    if levels:
        gauge = metrics.add(name=ACTIVE).gauge
        for node, value in levels.items():
            point = gauge.data_points.add(time_unix_nano=int(ts * 1e9), as_int=value)
            point.attributes.add(key="node").value.string_value = node
    if refuels:
        metrics.add(name=REFUELS).sum.data_points.add(time_unix_nano=int(ts * 1e9), as_int=refuels)
    store.insert_metrics(otlp.parse_metrics(request.SerializeToString()))


def _kept(run: str, name: str = ACTIVE) -> list[tuple[float, float]]:
    rows = store.read_connection().execute(
        "SELECT ts, value FROM metrics WHERE run_id = ? AND name = ? ORDER BY ts, rowid", (run, name)
    )
    return [(row["ts"], row["value"]) for row in rows]


def test_a_restated_level_is_stored_once_and_each_change_is_stored() -> None:
    for ts, value in ((10, 1), (20, 1), (30, 0), (40, 0), (50, 1)):
        _send("R1", ts, {"plan": value})

    assert _kept("R1") == [(10, 1), (30, 0), (50, 1)]


def test_one_level_never_hides_another_nodes_or_another_runs() -> None:
    _send("R1", 10, {"plan": 1, "build": 1})
    _send("R2", 20, {"plan": 1})

    assert _kept("R1") == [(10, 1), (10, 1)]
    assert _kept("R2") == [(20, 1)]


def test_two_equal_counts_are_two_events() -> None:
    _send("R1", 10, {}, refuels=1)
    _send("R1", 20, {}, refuels=1)

    assert _kept("R1", REFUELS) == [(10, 1), (20, 1)]


def test_a_deleted_run_that_reports_again_stores_its_level_again() -> None:
    _send("R1", 10, {"plan": 1})
    store.delete_run_telemetry("R1")
    _send("R1", 20, {"plan": 1})

    assert _kept("R1") == [(20, 1)]


def test_a_level_older_than_the_retention_is_stored_again() -> None:
    _send("R1", 10, {"plan": 1})
    store.prune(retention_days=1, now=10 + 2 * 86400)
    _send("R1", 200000, {"plan": 1})

    assert _kept("R1") == [(200000, 1)]
