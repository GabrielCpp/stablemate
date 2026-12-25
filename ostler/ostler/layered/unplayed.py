"""The ends of an entry, and the reason a book gives for one that no play can meet."""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ostler import words
from ostler.layered import walking, wiring


def ends_of(entry: Any) -> list[Any]:
    """The ends an entry can meet: those it answers, and those of each core its page runs."""
    runs = [each.of[0] for each in vars(entry).values() if isinstance(each, (words.Runs, words.Loads))]
    return list(dict.fromkeys([*(getattr(entry, "answers", None) or {}), *(end for core in runs for end in core.results)]))


def reasons(element: Any) -> dict[Any, str]:
    """Why no play can meet each end of an entry. The end `None` stands for the entry as a whole."""
    left = getattr(element, "unplayed", None)
    return left if isinstance(left, dict) else {} if left is None else {None: left}


def reason(ns: dict[str, Any], entry: Any, end: Any = None) -> str:
    """The reason the entry gives for an end, or else what surrounds it."""
    for element in (entry, *(each for each in wiring.sub_of(ns, words.Around) if wiring.covers(each, entry))):
        told = reasons(element)
        if end in told or None in told:
            return told.get(end) or told[None]
    return ""


def unexplained(ns: dict[str, Any]) -> Iterator[str]:
    """An end that no play meets and nobody says why, or that the entry does not have."""
    for element in (*walking.sub(ns, words.Entry), *walking.sub(ns, words.Around)):
        for end, why in reasons(element).items():
            named = f"{element.__name__}.unplayed" + (f", {getattr(end, '__name__', end)}" if end is not None else "")
            if not (isinstance(why, str) and len(why.split()) > 2):
                yield f"{named}: nobody says why no play can meet it"
            if end is not None and end not in ends_of(element):
                yield f"{named}: it is no end that {element.__name__} answers"
