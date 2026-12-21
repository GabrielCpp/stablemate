"""How a run stopped and started again, read from the events log its folder keeps."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from groom.causes import words

KILLED = "killed"


@dataclass(frozen=True, slots=True)
class RunStops:
    """Every stop of one run by its cause, and the rewinds an operator made."""

    stops: dict[str, int]
    rewinds: int

    def to_dict(self) -> dict[str, Any]:
        return {"stops": self.stops, "rewinds": self.rewinds}


def _events(path: Path) -> list[dict[str, Any]]:
    """Every whole line of the log; a live run may be halfway through writing the last one."""
    *whole, _unfinished = path.read_text().split("\n")
    return [json.loads(line) for line in whole if line.strip()]


def _cause(error: str) -> str:
    """A recorded interrupt cause in the words groom uses, or the head of its first line."""
    head = error.strip().splitlines()[0].split(":")[0].split(" for node ")[0].strip() if error.strip() else "unknown"
    return words(error) or head[:60]


def read(run_dir: str, processes: int) -> RunStops | None:
    """The stops of the run kept in ``run_dir``, or None when the folder is not on this machine.

    A process that ended with no interrupted or terminal line was killed: the run took
    ``processes`` processes, so every one before the last ended somehow, and the events log names
    every way but a kill.
    """
    folder = Path(run_dir)
    events_path = folder / "events.jsonl"
    if not folder.is_dir():
        return None
    events = _events(events_path) if events_path.is_file() else []
    causes = Counter(_cause(str(event.get("error") or "")) for event in events if event.get("phase") == "interrupted")
    endings = [str(event.get("terminal") or "") for event in events if event.get("phase") == "terminal"]
    recorded = sum(causes.values()) + max(0, len(endings) - 1)
    stops = dict(causes)
    if processes - 1 > recorded:
        stops[KILLED] = processes - 1 - recorded
    return RunStops(stops=stops, rewinds=sum(1 for event in events if event.get("phase") == "rewind"))
