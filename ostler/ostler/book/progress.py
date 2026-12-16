"""What a run says on stderr while it plays, and the verdict block it ends its stdout with."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from typing import TextIO

from ostler.book.filmed import video_note
from ostler.book.journey import JourneyResult
from ostler.book.limits import IN_A_ROW, Limit

CLOCK: Callable[[], float] = time.monotonic
NAMED_FAILURES = 50


class Progress:
    """Writes one flushed line to its stream as each journey ends and as each phase starts and ends."""

    def __init__(self, stream: TextIO | None = None, clock: Callable[[], float] | None = None) -> None:
        self.stream = stream
        self.clock = clock

    def now(self) -> float:
        return (self.clock or CLOCK)()

    def say(self, line: str) -> None:
        out = self.stream or sys.stderr
        out.write(line + "\n")
        out.flush()

    def journey(self, at: int, total: int, name: str, verdict: str, started: float) -> None:
        self.say(f"[{at}/{total}] {name} {verdict} {self.now() - started:.1f}s")

    def phase(self, name: str) -> float:
        self.say(f"{name}: start")
        return self.now()

    def done(self, name: str, started: float) -> None:
        self.say(f"{name}: end {self.now() - started:.1f}s")


def journey_lines(result: JourneyResult, limit: Limit, took: float) -> list[str]:
    """What stdout says of a journey that ended: its verdict and its time, the limit it outlived, and each step that failed or was skipped."""
    name = result.journey.title()
    lines = [f"{result.verdict}  {name}  ({len(result.steps)} steps, {took:.1f}s)" + ("  [alone]" if result.journey.alone else "")]
    if result.timed_out:
        last = result.steps[-1].text if result.steps else "no step ended"
        lines += [f"      stopped at its limit of {limit.seconds:.0f} s: {limit.why}", f"      last step taken: {last}",
                  f"      to play it alone with more time: --journey {name} --partial --journey-minutes {2 * limit.seconds / 60:.0f}"]
    for step in result.steps:
        if not step.ok:
            lines.append(f"      at: {step.text}\n      {step.note}" + video_note(result.video, step.at, step.shot))
        elif step.skipped:
            lines.append(f"      {step.note}")
    return lines


def tally(results: list[JourneyResult]) -> str:
    verdicts = [r.verdict for r in results]
    skipped = verdicts.count("SKIP")
    late = verdicts.count("TIMEOUT")
    return (f"{verdicts.count('PASS')} pass, {verdicts.count('FAIL')} fail"
            + (f", {late} timed out" if late else "") + (f", {skipped} skipped" if skipped else ""))


def stopped_line(left: int) -> str:
    return f"stopped after {IN_A_ROW} timeouts in a row: {left} journeys, the cells, the input classes and the platform not played"


def verdict_lines(results: list[JourneyResult], red: list[str]) -> list[str]:
    """The counts of the run, the parts that made it red, and the name of each failing journey, at most `NAMED_FAILURES` of them."""
    failing = sorted((r for r in results if not r.ok), key=lambda r: r.verdict != "TIMEOUT")
    lines = ["verdict", tally(results), f"red: {', '.join(red)}" if red else "green"]
    lines += [f"{r.verdict}  {r.journey.title()}" for r in failing[:NAMED_FAILURES]]
    if len(failing) > NAMED_FAILURES:
        lines.append(f"and {len(failing) - NAMED_FAILURES} more failing journeys")
    return lines
