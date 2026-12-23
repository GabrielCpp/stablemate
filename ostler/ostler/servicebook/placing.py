"""The place of one part of a screen against another, as a book states it."""

from __future__ import annotations

import sys
from collections.abc import Iterable
from typing import Any, ClassVar

SLACK = 1
Box = tuple[float, float, float, float]


def lies_in(box: Box, outer: Box) -> bool:
    return box[0] >= outer[0] and box[1] >= outer[1] and box[2] <= outer[2] and box[3] <= outer[3]


def beneath(label: Box, others: Iterable[Box]) -> Box:
    """The part of a screen a label speaks for: what lies under it, down to the next label that starts at the same left edge."""
    return 0, label[3], sys.maxsize, min((each[1] for each in others if each[0] == label[0] and each[1] >= label[3]), default=sys.maxsize)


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


class Legible(Place):
    """Each part's text stands out from its background by at least a WCAG contrast ratio."""

    def __init__(self, *parts: Any, contrast: float = 4.5) -> None:
        if not parts:
            raise ValueError("Legible() names no part")
        if not 1 <= contrast <= 21:
            raise ValueError(f"Legible() takes a contrast between 1 and 21, and got {contrast!r}")
        self.parts, self.contrast = parts, contrast

    def __str__(self) -> str:
        return f"shows {', '.join(each.name for each in self.parts)} at {self.contrast:g} to 1 or more"


class OnDark(Place):
    """Each part's text stands on a dark ground, as every part does in a dark theme."""

    ground: ClassVar[str] = "dark"

    def __init__(self, *parts: Any) -> None:
        if not parts:
            raise ValueError(f"{type(self).__name__}() names no part")
        self.parts = parts

    def __str__(self) -> str:
        return f"shows {', '.join(each.name for each in self.parts)} on a {self.ground} ground"


class OnLight(OnDark):
    """Each part's text stands on a light ground, as every part does in a light theme."""

    ground = "light"


def _shared(first: Box, second: Box, start: int) -> float:
    return min(first[start + 2], second[start + 2]) - max(first[start], second[start])
