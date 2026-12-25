"""How long the stack waits for a part, and the loop that waits."""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterator, Mapping
from typing import Any

SHOWS_SECONDS = 20


def patience(told: Mapping[str, Any], floor: float) -> float:
    """How long a part may take to answer: the stack's floor, or the time its healthcheck gives it to start and settle."""
    check = told.get("healthcheck")
    if not check:
        return float(floor)
    settles = _seconds(check.get("start_period", "0s")) + _seconds(check.get("interval", "30s")) * int(check.get("retries", 3))
    return max(float(floor), settles)


def _seconds(duration: object) -> float:
    units = {"us": 1e-6, "ms": 1e-3, "s": 1.0, "m": 60.0, "h": 3600.0}
    return sum(float(amount) * units[unit] for amount, unit in re.findall(r"(\d+(?:\.\d+)?)(us|ms|h|m|s)", str(duration)))


def patiently(
    seconds: float, step: float = 0.1, *, now: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep
) -> Iterator[None]:
    """Tries again until a try began with `seconds` passed, so a slow try never takes the last one away."""
    began = now()
    end = began + seconds
    yield
    while began < end:
        sleep(step)
        began = now()
        yield
