"""Which elements prove a change of code many features share, so that a play asks it once and not once per caller."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.changes import Changes, same
from ostler.servicebook.loading import Book, Library

KEPT_BY_MANY = (words.State, words.Record)


@dataclass
class Landing:
    """One changed symbol: the pointers it lands on, the declarations it names, whether it is where data is kept, and the elements it reaches."""

    symbol: str
    pointers: set[str]
    things: set[int]
    stored: bool = False
    hits: list[Any] = field(default_factory=list)


def feature_of(book: Book, element: Any) -> str:
    """The folder or file right under the book that holds an element, or its whole path in a book laid out by surface."""
    inside = element.__module__.removeprefix(f"{book.module}.").split(".")
    return ".".join(inside) if inside[0] == "surface" else inside[0]


def is_data(changes: Changes, landing: Landing) -> bool:
    """Whether the change is of something stored. Every reader of it can come out differently, so one reader proves nothing for another."""
    if landing.things or landing.stored:
        return True
    return any(same(place.pointer, landing.symbol) and isinstance(place.element, type) and issubclass(place.element, KEPT_BY_MANY)
               for place in changes.places)


def prove_once(
    library: Library, changes: Changes, landings: Iterable[Landing], walks: Callable[[Any], int],
) -> tuple[dict[int, list[Landing]], list[str]]:
    """The changes each element has to prove, with a line for each change that fewer elements prove than it reaches.

    A change inside one feature is proved by all it reaches there. A change that spans features is proved by the feature
    most of the change is about. When it reaches none of them, one element proves it: one already selected, or the one the fewest journeys walk."""
    proofs: dict[int, list[Landing]] = {}
    spread: dict[str, list[tuple[Landing, dict[str, list[Any]]]]] = {}
    own: dict[str, Counter[str]] = {}
    said: list[str] = []
    for landing in landings:
        if not landing.hits:
            continue
        data = is_data(changes, landing)
        by_book: dict[str, dict[str, list[Any]]] = {}
        for each in landing.hits:
            book = library.home(each)
            by_book.setdefault(book.module, {}).setdefault(feature_of(book, each), []).append(each)
        for module, features in by_book.items():
            if len(features) == 1:
                own.setdefault(module, Counter()).update(features.keys())
            if len(features) == 1 or data:
                for each in (one for held in features.values() for one in held):
                    proofs.setdefault(id(each), []).append(landing)
            else:
                spread.setdefault(module, []).append((landing, features))
    for module, wide in spread.items():
        ranked = [name for name, _ in own.get(module, Counter[str]()).most_common()]
        for landing, features in wide:
            reached = [one for held in features.values() for one in held]
            chosen = features.get(next((name for name in ranked if name in features), ""), [])
            if not chosen:
                chosen = [next((one for one in reached if id(one) in proofs), None) or min(reached, key=lambda one: walks(one) or math.inf)]
            for each in chosen:
                proofs.setdefault(id(each), []).append(landing)
            named = ", ".join(sorted(one.__name__ for one in chosen))
            said.append(f"{landing.symbol} reaches {len(reached)} elements of {module} and is proved by {named}")
    return proofs, said
