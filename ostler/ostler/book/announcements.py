"""What a screen reader hears of the texts a book states as announced. A text is heard once when it appears or changes,
at the urgency the book states, and never again while it stands. A screen that comes to show one text in several places
may say it once for each. A text that stood and is gone may be heard once, because the panel that replaced its own can raise
it anew and close before the look. Each judgement starts where the last one ended, so a
repeat that comes between two steps, such as at a resize, is heard too. So is a text that came just after the last look."""

from __future__ import annotations

import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Callable

from ostler.book.nodedriver import NodeDriver
from ostler.book.phases import ASSERTIVE, POLITE
from ostler.book.screen import Component, Screen

URGENCIES = {1: POLITE, 2: ASSERTIVE}

Said = tuple[str, int]


@dataclass(frozen=True)
class Stood:
    """What a stated text reads, and in how many places the window shows it."""

    names: tuple[str, ...] = ()
    places: int = 0


Standing = dict[str, Stood]


@dataclass
class Announcements:
    """The texts that stood at the last judgement, and what the app said since."""

    stated: dict[str, Component] = field(default_factory=dict)
    standing: Standing = field(default_factory=dict)
    heard: list[Said] = field(default_factory=list)

    def begin(self, standing: Standing) -> None:
        self.standing = standing
        self.heard = []

    def missing(self, now: Standing) -> bool:
        """Whether a text that appeared or changed has not been heard yet."""
        return any(not self.said(stood.names) for name, stood in now.items() if stood.names != self.standing.get(name, Stood()).names)

    def said(self, names: tuple[str, ...]) -> list[str]:
        return [URGENCIES.get(urgency, "with no urgency") for text, urgency in self.heard if text in names]

    def judge(self, now: Standing, last: list[Said]) -> list[str]:
        """What was heard against the texts that stand now, which the next judgement starts from. A text of `last`, heard
        after the look, that no look has shown yet appeared since, so the next judgement still counts it."""
        shown = {text for stood in (*self.standing.values(), *now.values()) for text in stood.names}
        faults = [fault for name, component in self.stated.items() if (fault := self.fault(name, component, now.get(name, Stood())))]
        self.begin(now)
        self.heard = [said for said in last if said[0] not in shown]
        return faults

    def fault(self, name: str, component: Component, now: Stood) -> str:
        before = self.standing.get(name, Stood())
        said = self.said(now.names or before.names)
        stands = now.names == before.names or not now.names
        gone = bool(before.names) and not now.names
        new = 1 if gone else now.places - before.places if stands else now.places
        if stands and (new <= 0 or not said or (gone and len(said) > new)):
            return f"{name} was already shown and a screen reader heard it again" if said else ""
        moved = "changed" if before.names and not stands else "appeared"
        if not said:
            return f"{name} {moved} and a screen reader heard nothing"
        if len(said) > new:
            return f"{name} {moved} and a screen reader heard it {len(said)} times"
        wrong = next((urgency for urgency in said if urgency != component.announced), None)
        return f"{name} was announced {wrong}, wanted {component.announced}" if wrong else ""


class Hearing(NodeDriver):
    """What `Desktop` hears of its app, as a screen reader would."""

    ask: Callable[..., dict[str, Any]]
    announcements: Announcements
    listening = False

    def feeding(self, screens: tuple[type[Screen], ...]) -> None:
        super().feeding(screens)
        self.announcements.stated = {c.found_by(self.lang): c for screen in screens for c in screen.components() if c.announced}

    def listen(self) -> None:
        """Judges from here on: what stands in the window, and what the app said until now, is not a step's doing."""
        if self.announcements.stated:
            standing = self.announced()
            self.ask("heard")
            self.announcements.begin(standing)
            self.listening = True

    def announced(self) -> Standing:
        """The stated texts the window shows, read once."""
        screen = self.nodes()
        found = {name: self.match(screen, component) for name, component in self.announcements.stated.items()}
        return {name: Stood(node.names, sum(each.names == node.names for each in screen))
                for name, node in found.items() if node is not None and node.names}

    def told(self) -> list[Said]:
        return [(text, urgency) for text, urgency in self.ask("heard")["heard"]]

    def announcement_faults(self, again: Iterable[str] = ()) -> list[str]:
        """What a screen reader heard since the last judgement against the stated texts. A text that appeared and was not
        heard yet is waited for within the driver's limit, and so is one of `again`, which an act raised while it stood."""
        if not self.announcements.stated or not self.listening:
            return []
        standing = self.announcements.standing
        raised = {standing[name].names for name in again if name in standing}
        self.announcements.standing = {name: stood for name, stood in standing.items() if stood.names not in raised}
        deadline = time.monotonic() + self.timeout
        while True:
            before = self.told()
            now = self.announced()
            last = self.told()
            self.announcements.heard += before + last
            if not self.announcements.missing(now) or time.monotonic() > deadline:
                return self.announcements.judge(now, last)
