"""The other books of the product a changed endpoint answers: each screen whose request it answers, with the interactions
that play the screen, and each resource that asks it, which no play reaches. A user of those apps meets the change
through them, though their own code did not change."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from ostler.book.eventmap import books
from ostler.book.links import links
from ostler.book.reach import screen_calls
from ostler.book.screen import Screen
from ostler.book.service import Service


@dataclass
class Dependent:
    module: str
    only: list[str] = field(default_factory=list)
    askers: list[str] = field(default_factory=list)
    endpoints: list[str] = field(default_factory=list)
    unplayed: list[str] = field(default_factory=list)


def dependents(module: str, service: Service[Any], calls: Iterable[str]) -> tuple[list[Dependent], list[str]]:
    """The books outside `module` whose screens or resources ask one of the named endpoints of it, and a note for each
    book of the product that could not be loaded."""
    wanted = set(calls) & {e.__name__ for e in service.endpoints}
    if not wanted:
        return [], []
    try:
        found, skipped = books(module, service)
    except ModuleNotFoundError as missing:
        return [], [f"dependent books not read: {missing}"]
    held: dict[str, Dependent] = {}
    for link in links(found):
        hit = [e.__name__ for owner, e in link.answers if owner == module and e.__name__ in wanted]
        if link.ask.module == module or not hit:
            continue
        entry = held.setdefault(link.ask.module, Dependent(link.ask.module))
        asker = link.ask.asker
        entry.askers = sorted({*entry.askers, asker.__name__})
        entry.endpoints = sorted({*entry.endpoints, *hit})
        plays = screen_calls(found[link.ask.module], asker) if issubclass(asker, Screen) else set()
        if plays:
            entry.only = sorted({*entry.only, *plays})
        elif asker.__name__ not in entry.unplayed:
            entry.unplayed.append(asker.__name__)
    notes = [f"dependent book {name} could not be loaded: {why}" for name, why in skipped.items()]
    return [held[name] for name in sorted(held)], notes
