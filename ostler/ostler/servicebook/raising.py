"""The texts an action raises again while they stand, which a screen reader must then hear once more."""

from __future__ import annotations

from collections.abc import Mapping

from ostler.servicebook import words
from ostler.servicebook.effects import Shows
from ostler.servicebook.loading import BookError


class Unheard:
    """A play that hears no screen reader."""

    def hold(self, case: Shows, due: list[words.Part]) -> None:
        if case.heard:
            raise BookError(f"{case} states heard, and only a desktop play hears what a screen reader is told")


class Raised(Unheard):
    """The texts the last action raised again, of the roles a screen reader hears."""

    def __init__(self, roles: Mapping[str, str]) -> None:
        self.roles = roles
        self.parts: tuple[words.Part, ...] | None = None

    def hold(self, case: Shows, due: list[words.Part]) -> None:
        for part in case.heard:
            if self.parts is None:
                raise BookError(f"{case} states heard outside an action, and a screen that is read raises nothing")
            if part not in due or part.role not in self.roles:
                raise BookError(f"{case} states {part.name} heard, and it shows no {' or '.join(self.roles)} of that name")
        if self.parts is not None:
            self.parts = case.heard
