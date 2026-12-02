"""The one decider of a run's state: a function of the records it left and the clock."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from groom.models import RunTelemetry

HEARTBEAT_S = 10.0
DEAD_AFTER_S = 6 * HEARTBEAT_S
END_GRACE_S = 5.0
WAITING_KINDS = frozenset({"operator", "machine"})
LISTED_AFTER_END_S = 24 * 3600.0


class RunStatus(StrEnum):
    ALIVE = "alive"
    BLOCKED = "blocked"
    DONE = "done"
    FAILED = "failed"
    INTERRUPTED = "interrupted"
    DEAD = "dead"


FINAL = frozenset({RunStatus.DONE, RunStatus.FAILED, RunStatus.INTERRUPTED, RunStatus.DEAD})

ENDED = frozenset({RunStatus.DONE, RunStatus.FAILED, RunStatus.INTERRUPTED})

LABELS = {
    RunStatus.ALIVE: "running",
    RunStatus.BLOCKED: "waiting on you",
    RunStatus.DONE: "done",
    RunStatus.FAILED: "failed",
    RunStatus.INTERRUPTED: "interrupted",
    RunStatus.DEAD: "dead",
}

_ENDINGS = {
    "terminal": RunStatus.DONE,
    "ended": RunStatus.DONE,
    "fail": RunStatus.FAILED,
    "aborted": RunStatus.FAILED,
    "interrupted": RunStatus.INTERRUPTED,
}


@dataclass(frozen=True, slots=True)
class Records:
    """What a run left: the emission time of its first record and of its newest heartbeat, its newest ending and when it was recorded, and whether it holds a question."""

    started_ts: float
    last_beat_ts: float
    ending: str = ""
    ended_ts: float = 0.0
    waiting: bool = False


def label_of(status: RunStatus) -> str:
    return LABELS[status]


def records_of(tel: RunTelemetry, waiting: bool) -> Records:
    return Records(
        started_ts=tel.first_seen_ts,
        last_beat_ts=tel.last_beat_ts,
        ending=tel.terminal,
        ended_ts=tel.terminal_ts,
        waiting=waiting,
    )


def of_run(tel: RunTelemetry, now: float, wait_kind: str = "") -> RunStatus:
    return run_status(records_of(tel, wait_kind in WAITING_KINDS), now)


def run_status(records: Records, now: float) -> RunStatus:
    """A run is over when its newest ending has no heartbeat after it, bar the flush the run itself makes while it closes. Otherwise it is dead after six silent beats, else waiting on a person or running."""
    ending = _ENDINGS.get(records.ending)
    if ending is not None and records.last_beat_ts <= records.ended_ts + END_GRACE_S:
        return ending
    if now - max(records.last_beat_ts, records.started_ts) > DEAD_AFTER_S:
        return RunStatus.DEAD
    return RunStatus.BLOCKED if records.waiting else RunStatus.ALIVE


def final_since(records: Records, now: float) -> float | None:
    """When the run reached its final state, or None while it is not in one."""
    status = run_status(records, now)
    if status not in FINAL:
        return None
    if status is RunStatus.DEAD:
        return max(records.last_beat_ts, records.started_ts) + DEAD_AFTER_S
    return records.ended_ts


def is_listed(records: Records, now: float) -> bool:
    """A run stays listed while it lives and for 24 h after it reaches a final state."""
    since = final_since(records, now)
    return since is None or now - since <= LISTED_AFTER_END_S
