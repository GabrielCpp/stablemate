"""A look that outlasts the wait still leaves the page one look after it."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from types import SimpleNamespace

import pytest

from ostler.servicebook.browsing import browsing
from ostler.servicebook.waiting import patiently


class Clock:
    """A clock that moves only when it is told to."""

    def __init__(self) -> None:
        self.time = 0.0

    def now(self) -> float:
        return self.time

    def moves(self, seconds: float) -> None:
        self.time += seconds


Tries = Callable[[Clock, float], Iterator[None]]


def _browsing(clock: Clock, seconds: float) -> Iterator[None]:
    page = SimpleNamespace(wait_for_timeout=lambda ms: clock.moves(ms / 1000))
    return browsing(SimpleNamespace(page=page, reopened=lambda: False), seconds, 1, now=clock.now)


def _patiently(clock: Clock, seconds: float) -> Iterator[None]:
    return patiently(seconds, 1, now=clock.now, sleep=clock.moves)


@pytest.mark.parametrize("tries", [_browsing, _patiently])
@pytest.mark.parametrize(("first_look", "began"), [(0, [0, 1, 2, 3]), (68, [0, 69])])
def test_the_last_look_begins_after_the_full_wait(tries: Tries, first_look: float, began: list[float]) -> None:
    clock, looks = Clock(), list[float]()
    for _ in tries(clock, 3):
        looks.append(clock.time)
        if len(looks) == 1:
            clock.moves(first_look)
    assert looks == began


@pytest.mark.parametrize("tries", [_browsing, _patiently])
def test_no_wait_is_one_look(tries: Tries) -> None:
    assert len(list(tries(Clock(), 0))) == 1
