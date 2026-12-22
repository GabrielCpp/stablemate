"""Which cases of a screen need the answer of a call the page never made."""

from __future__ import annotations

from collections.abc import Mapping, Sequence, Set
from typing import Any

from ostler.servicebook.cases import Key, Row
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.values import Asked


def goes_without(outcomes: Outcomes, of: Any, asked: Asked, met: Mapping[Key, frozenset[str]], unknown: set[Key]) -> list[Row]:
    """The cases a request may be whose outcome stays the same whatever the values nobody knows are.
    A choice the code makes for itself may be any of its values here, since skipping a call may be what it chose."""
    allowed, rows = outcomes.allowed(of, asked, met, chosen=True), outcomes.rows(of)
    kept = [at for at, key in enumerate(allowed) if key not in unknown]
    may = [*allowed.values()]
    return [row for row in rows if _some_left(
        [row.values[at] & may[at] for at in kept],
        [[other.values[at] for at in kept] for other in rows if other.outcome != row.outcome])]


def tells(outcomes: Outcomes, of: Any, keys: set[Key]) -> bool:
    """Whether some case of an element is told from another by one of these values."""
    groups = outcomes.reader.groups(of)
    return any(key in keys and values != {*group.names}
               for row in outcomes.rows(of) for (key, group), values in zip(groups.items(), row.values, strict=True))


def _some_left(among: Sequence[Set[str]], taken: Sequence[Sequence[Set[str]]]) -> bool:
    """Whether a choice of one value each is in none of the combinations already taken."""
    if not all(among):
        return False
    if not taken:
        return True
    first, rest = taken[0], taken[1:]
    if any(own.isdisjoint(other) for own, other in zip(among, first, strict=True)):
        return _some_left(among, rest)
    return any(_some_left([*among[:at], own - other, *among[at + 1:]], rest)
               for at, (own, other) in enumerate(zip(among, first, strict=True)))
