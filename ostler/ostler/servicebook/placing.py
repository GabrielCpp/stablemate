"""The place of one part of a screen against another, as a book states it."""

from __future__ import annotations

from typing import Any, ClassVar

SLACK = 1
Box = tuple[float, float, float, float]


class Place:
    """Two parts of a screen and how the first sits against the second."""

    told: ClassVar[str]

    def __init__(self, first: Any, second: Any) -> None:
        self.parts = (first, second)

    def __str__(self) -> str:
        first, second = (each.name for each in self.parts)
        return f"shows {first} {self.told} {second}"

    def holds(self, first: Box, second: Box) -> bool:
        raise NotImplementedError


class LeftOf(Place):
    """The first ends before the second starts, and the two share some height."""

    told = "left of"

    def holds(self, first: Box, second: Box) -> bool:
        return first[2] <= second[0] + SLACK and _shared(first, second, 1) > 0


class Above(Place):
    """The first ends before the second starts, and the two share some width."""

    told = "above"

    def holds(self, first: Box, second: Box) -> bool:
        return first[3] <= second[1] + SLACK and _shared(first, second, 0) > 0


class Over(Place):
    """The first covers some of the second, as a drawer or a dialog does."""

    told = "over"

    def holds(self, first: Box, second: Box) -> bool:
        return min(_shared(first, second, 0), _shared(first, second, 1)) > SLACK


def _shared(first: Box, second: Box, start: int) -> float:
    return min(first[start + 2], second[start + 2]) - max(first[start], second[start])
