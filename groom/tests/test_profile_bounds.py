"""The time a run's profile covers, and what reading it costs as samples pile up."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from groom import store

NAMES = ("workhorse.gas", "workhorse.node.active", "workhorse.wait.active")


@pytest.fixture(autouse=True)
def _database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
    store.reset()
    yield
    store.reset()


def _samples(run: str, name: str, first: int, count: int) -> None:
    store.insert_metrics([
        {"run_id": run, "name": name, "ts": float(first + number), "value": 1.0, "attrs": {}}
        for number in range(count)
    ])


def _steps(run: str) -> int:
    ticks = 0

    def tick() -> int:
        nonlocal ticks
        ticks += 1
        return 0

    conn = store.read_connection()
    conn.set_progress_handler(tick, 10)
    try:
        assert store.run_profile(run) is not None
    finally:
        conn.set_progress_handler(None, 0)
    return ticks


def test_the_bounds_span_every_metric_of_the_run_and_no_other() -> None:
    _samples("live", NAMES[0], 500, 3)
    _samples("live", NAMES[1], 100, 3)
    _samples("live", NAMES[2], 900, 3)
    _samples("other", NAMES[1], 1, 2000)

    profile = store.run_profile("live")

    assert profile is not None
    assert (profile["observed_start_ts"], profile["observed_end_ts"]) == (100.0, 902.0)
    assert store.run_profile("absent") is None


def test_reading_a_profile_costs_the_same_however_many_samples_the_run_sent() -> None:
    for name in NAMES:
        _samples("short", name, 100, 50)
        _samples("long", name, 100, 5000)

    _steps("short")

    assert _steps("long") <= _steps("short") + 5
