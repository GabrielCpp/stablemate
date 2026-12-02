"""The one decider of a run's state: a function of the records it left and the clock."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

HEARTBEAT_S = 10.0
DEAD_AFTER_S = 6 * HEARTBEAT_S
LISTED_AFTER_END_S = 24 * 3600.0


class RunStatus(StrEnum):
    ALIVE = "alive"
    BLOCKED = "blocked"
    DONE = "done"
    FAILED = "failed"
    INTERRUPTED = "interrupted"
    DEAD = "dead"


FINAL = frozenset({RunStatus.DONE, RunStatus.FAILED, RunStatus.INTERRUPTED, RunStatus.DEAD})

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


def run_status(records: Records, now: float) -> RunStatus:
    """A run is over when its newest ending has no heartbeat after it. Otherwise it is dead after six silent beats, else waiting on a person or running."""
    ending = _ENDINGS.get(records.ending)
    if ending is not None and records.last_beat_ts <= records.ended_ts:
        return ending
    if now - max(records.last_beat_ts, records.started_ts) > DEAD_AFTER_S:
        return RunStatus.DEAD
    return RunStatus.BLOCKED if records.waiting else RunStatus.ALIVE
