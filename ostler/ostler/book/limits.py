"""How long a journey may play: three times the slowest of its last five passes on this machine, three times the author's
estimate before it ever passed here, and ten minutes when nobody stated one. No limit is under one minute."""

from __future__ import annotations

import json
import math
import os
import sys
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, cast

from platformdirs import user_state_dir

from ostler.book.journey import Journey, JourneyResult
from ostler.environments.runtime import checkout_home

CLOCK: Callable[[], float] = time.monotonic
HOME_ENV = "OSTLER_PLAYS_HOME"
FACTOR = 3
KEPT = 5
IN_A_ROW = 2
FIRST_LIMIT_S = 600.0
SHORTEST_LIMIT_S = 60.0


class Allowed:
    """The time the journey being played has left. Class state, like `Deliveries`: a run is one process."""

    began: ClassVar[float] = 0.0
    limit_s: ClassVar[float | None] = None

    @classmethod
    def begin(cls, limit_s: float) -> None:
        cls.began = CLOCK()
        cls.limit_s = limit_s

    @classmethod
    def left(cls, most: float = FIRST_LIMIT_S) -> float:
        """The seconds one step may still wait: `most`, or what the journey has left when that is less."""
        if cls.limit_s is None:
            return most
        return min(most, max(0.001, cls.began + cls.limit_s - CLOCK()))

    @classmethod
    def left_ms(cls, most_ms: float) -> int:
        return math.ceil(cls.left(most_ms / 1000) * 1000)

    @classmethod
    def over(cls) -> bool:
        return cls.limit_s is not None and CLOCK() - cls.began >= cls.limit_s

    @classmethod
    def steps(cls, result: JourneyResult, steps: Iterable[object]) -> Iterator[object]:
        """The steps while the journey has time left. The step after its limit is never taken."""
        for step in steps:
            if cls.over():
                result.timed_out = True
                return
            yield step

    @classmethod
    def finish(cls, result: JourneyResult) -> None:
        """Closes the journey's time. A step that failed once the time was up is a timeout."""
        result.took_s = CLOCK() - cls.began
        result.limit_s = cls.limit_s or 0.0
        result.timed_out = result.timed_out or (cls.over() and not result.ok)
        cls.limit_s = None


@dataclass(frozen=True)
class Limit:
    seconds: float
    why: str


def home() -> Path:
    override = os.environ.get(HOME_ENV, "")
    return Path(override) if override else Path(user_state_dir("stablemate")) / "ostler" / "plays"


def passes_file(root: str, module: str) -> Path:
    """Where this machine keeps the pass times of a book. Every worktree of its repository shares the file."""
    return home() / checkout_home(Path(root).resolve()).name / f"{module}.json"


class Limits:
    """The limit of each journey of one run, and the times of the ones that pass."""

    def __init__(self, path: Path, given_minutes: float | None = None) -> None:
        self.path = path
        self.given_minutes = given_minutes
        self.timeouts_in_a_row = 0

    @property
    def stopped(self) -> bool:
        return self.timeouts_in_a_row >= IN_A_ROW

    def passes(self) -> dict[str, list[float]]:
        try:
            held = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return cast("dict[str, list[float]]", held) if isinstance(held, dict) else {}

    def of(self, journey: type[Journey]) -> Limit:
        if self.given_minutes is not None:
            return Limit(self.given_minutes * 60, "given to this run")
        past = self.passes().get(journey.title(), [])
        if past:
            return longer(max(past), f"the slowest of its last {len(past)} pass{'es' if len(past) > 1 else ''} here")
        if journey.estimate_s:
            return longer(journey.estimate_s, "the book's estimate")
        return Limit(FIRST_LIMIT_S, "it states no estimate and never passed here")

    def keep(self, result: JourneyResult) -> None:
        if result.timed_out:
            self.timeouts_in_a_row += 1
        elif not result.skipped:
            self.timeouts_in_a_row = 0
        if not result.ok or result.skipped:
            return
        held = self.passes()
        name = result.journey.title()
        held[name] = [*held.get(name, []), round(result.took_s, 1)][-KEPT:]
        written = self.path.with_name(f"{self.path.name}.{os.getpid()}")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            written.write_text(json.dumps(held, indent=1, sort_keys=True) + "\n", encoding="utf-8")
            os.replace(written, self.path)
        except OSError as refused:
            print(f"the time {name} took is not kept: {refused}", file=sys.stderr)


def longer(seconds: float, what: str) -> Limit:
    allowed = FACTOR * seconds
    if allowed < SHORTEST_LIMIT_S:
        return Limit(SHORTEST_LIMIT_S, f"the shortest limit; {what} is {seconds:.0f} s")
    return Limit(allowed, f"{FACTOR} times {what}, {seconds:.0f} s")
