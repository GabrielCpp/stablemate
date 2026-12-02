"""One function says what state a run is in, from the records it left and the clock."""
from __future__ import annotations

import pytest

from groom.status import DEAD_AFTER_S, HEARTBEAT_S, Records, RunStatus, label_of, run_status

NOW = 10_000.0


def _records(**fields: object) -> Records:
    return Records(**{"started_ts": NOW - 500, "last_beat_ts": NOW - 2, **fields})


@pytest.mark.parametrize(
    ("name", "records", "expected"),
    [
        ("a fresh heartbeat", _records(), RunStatus.ALIVE),
        ("a heartbeat just inside the window", _records(last_beat_ts=NOW - DEAD_AFTER_S), RunStatus.ALIVE),
        ("a heartbeat just outside the window", _records(last_beat_ts=NOW - DEAD_AFTER_S - 1), RunStatus.DEAD),
        ("a run that never beat and began long ago", _records(last_beat_ts=0.0), RunStatus.DEAD),
        ("a run that never beat and began just now", _records(last_beat_ts=0.0, started_ts=NOW - 5), RunStatus.ALIVE),
        ("a beating run holding a question", _records(waiting=True), RunStatus.BLOCKED),
        ("a silent run holding a question", _records(waiting=True, last_beat_ts=NOW - 600), RunStatus.DEAD),
        ("a clean ending", _records(ending="terminal", ended_ts=NOW - 30, last_beat_ts=NOW - 31), RunStatus.DONE),
        ("a failed ending", _records(ending="fail", ended_ts=NOW - 30, last_beat_ts=NOW - 31), RunStatus.FAILED),
        ("an aborted ending", _records(ending="aborted", ended_ts=NOW - 30, last_beat_ts=NOW - 31), RunStatus.FAILED),
        ("an interrupted ending", _records(ending="interrupted", ended_ts=NOW - 30, last_beat_ts=NOW - 31), RunStatus.INTERRUPTED),
        ("an ending long after the last beat", _records(ending="fail", ended_ts=NOW - 5000, last_beat_ts=NOW - 5001), RunStatus.FAILED),
        ("a reload is no ending", _records(ending="reload", ended_ts=NOW - 30), RunStatus.ALIVE),
        ("recovered after a failure", _records(ending="fail", ended_ts=NOW - 30, last_beat_ts=NOW - 2), RunStatus.ALIVE),
        ("recovered after an interruption", _records(ending="interrupted", ended_ts=NOW - 30, last_beat_ts=NOW - 2), RunStatus.ALIVE),
        ("recovered after a failure, then waiting", _records(ending="fail", ended_ts=NOW - 30, waiting=True), RunStatus.BLOCKED),
        ("recovered after a failure, then vanished", _records(ending="fail", ended_ts=NOW - 900, last_beat_ts=NOW - 600), RunStatus.DEAD),
        ("a backfill older than the ending", _records(ending="fail", ended_ts=NOW - 30, last_beat_ts=NOW - 40), RunStatus.FAILED),
        ("a backfill older than the window", _records(last_beat_ts=NOW - 3 * DEAD_AFTER_S, started_ts=NOW - 5 * DEAD_AFTER_S), RunStatus.DEAD),
    ],
)
def test_the_state_follows_the_records_and_the_clock(name: str, records: Records, expected: RunStatus) -> None:
    assert run_status(records, NOW) is expected, name


def test_a_final_state_does_not_depend_on_the_clock() -> None:
    records = _records(ending="fail", ended_ts=NOW - 30, last_beat_ts=NOW - 31)
    assert run_status(records, NOW) is run_status(records, NOW + 100 * DEAD_AFTER_S) is RunStatus.FAILED


def test_the_same_records_read_dead_once_the_clock_passes_the_window() -> None:
    records = _records(last_beat_ts=NOW)
    assert run_status(records, NOW + DEAD_AFTER_S - 1) is RunStatus.ALIVE
    assert run_status(records, NOW + DEAD_AFTER_S + 1) is RunStatus.DEAD


def test_the_window_is_six_missed_beats() -> None:
    assert DEAD_AFTER_S == 6 * HEARTBEAT_S == 60


@pytest.mark.parametrize(
    ("status", "words"),
    [
        (RunStatus.ALIVE, "running"),
        (RunStatus.BLOCKED, "waiting on you"),
        (RunStatus.DONE, "done"),
        (RunStatus.FAILED, "failed"),
        (RunStatus.INTERRUPTED, "interrupted"),
        (RunStatus.DEAD, "dead"),
    ],
)
def test_each_state_has_one_label(status: RunStatus, words: str) -> None:
    assert label_of(status) == words
