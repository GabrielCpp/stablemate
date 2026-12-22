"""What a screen reader hears of the texts a book states as announced. A text is heard once when it appears or changes,
at the urgency the book states, and never again while it stands. Each judgement starts where the last one ended, so a
repeat that comes between two steps, such as at a resize, is heard too."""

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
Standing = dict[str, tuple[str, ...]]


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
        return any(not self.said(names) for name, names in now.items() if names != self.standing.get(name))

    def said(self, names: tuple[str, ...]) -> list[str]:
        return [URGENCIES.get(urgency, "with no urgency") for text, urgency in self.heard if text in names]

    def judge(self, now: Standing) -> list[str]:
        """What was heard against the texts that stand now, which the next judgement starts from."""
        faults = [fault for name, component in self.stated.items() if (fault := self.fault(name, component, now.get(name, ())))]
        self.begin(now)
        return faults

    def fault(self, name: str, component: Component, names: tuple[str, ...]) -> str:
        before = self.standing.get(name, ())
        said = self.said(names or before)
        if names == before or not names:
            return f"{name} was already shown and a screen reader heard it again" if said else ""
        moved = "changed" if before else "appeared"
        if not said:
            return f"{name} {moved} and a screen reader heard nothing"
        if len(said) > 1:
            return f"{name} {moved} and a screen reader heard it {len(said)} times"
        return "" if said[0] == component.announced else f"{name} was announced {said[0]}, wanted {component.announced}"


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
        return {name: node.names for name, node in found.items() if node is not None and node.names}

    def announcement_faults(self, again: Iterable[str] = ()) -> list[str]:
        """What a screen reader heard since the last judgement against the stated texts. A text that appeared and was not
        heard yet is waited for within the driver's limit, and so is one of `again`, which an act raised while it stood."""
        if not self.announcements.stated or not self.listening:
            return []
        for name in again:
            self.announcements.standing.pop(name, None)
        deadline = time.monotonic() + self.timeout
        while True:
            now = self.announced()
            self.announcements.heard += [(text, urgency) for text, urgency in self.ask("heard")["heard"]]
            if not self.announcements.missing(now) or time.monotonic() > deadline:
                return self.announcements.judge(now)
