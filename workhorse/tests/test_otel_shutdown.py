from __future__ import annotations

from typing import Any

import pytest

from workhorse import otel


def test_otel_shutdown_stops_metrics_before_traces(monkeypatch: pytest.MonkeyPatch) -> None:
    order: list[str] = []
    shutdowns: list[Any] = []

    class _Provider:
        def __init__(self, name: str) -> None:
            self.name = name

        def shutdown(self) -> None:
            order.append(self.name)

    class _TracerProvider(_Provider):
        def __init__(self, **_kwargs: Any) -> None:
            super().__init__("traces")

        def add_span_processor(self, _processor: Any) -> None:
            return None

        def get_tracer(self, _name: str) -> Any:
            return object()

    class _MeterProvider(_Provider):
        def __init__(self, **_kwargs: Any) -> None:
            super().__init__("metrics")

        def get_meter(self, _name: str) -> Any:
            return object()

    class _FakeTelemetry:
        def __init__(self, _trace: Any, _tracer: Any, _meter: Any, shutdown: Any, _beat: float) -> None:
            shutdowns.append(shutdown)

        def start_root(self, _workflow: str) -> None:
            return None

        def start_heartbeat(self) -> None:
            return None

    from opentelemetry.sdk import metrics as sdk_metrics
    from opentelemetry.sdk import trace as sdk_trace
    from opentelemetry.sdk.metrics import export as metric_export
    from opentelemetry.sdk.trace import export as trace_export

    monkeypatch.setattr(sdk_trace, "TracerProvider", _TracerProvider)
    monkeypatch.setattr(trace_export, "BatchSpanProcessor", lambda _exp: object())
    monkeypatch.setattr(sdk_metrics, "MeterProvider", _MeterProvider)
    monkeypatch.setattr(metric_export, "PeriodicExportingMetricReader", lambda *a, **k: object())
    monkeypatch.setattr(otel, "_build_logs", lambda _res, _ep: None)
    monkeypatch.setattr(otel, "OtelTelemetry", _FakeTelemetry)

    from workhorse import logsetup

    monkeypatch.setattr(logsetup, "attach_otel", lambda _lp: None)

    telemetry = otel._build("wf", "run-1", None, otel.OtelSettings(endpoint="http://127.0.0.1:4318"), "")
    assert telemetry is not None
    shutdowns[0]()
    assert order == ["metrics", "traces"]
