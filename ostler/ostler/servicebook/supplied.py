"""The values a book leaves to the run: a secret of the stack, the address of an entry, a value made new each time."""

from __future__ import annotations

import sys
from functools import cached_property
from typing import Any

from ostler.servicebook.fresh import new_secret


class Secret:
    """A secret of the stack by its name, or one made up at its first use and the same at every later one."""

    def __init__(self, name: str | None) -> None:
        self.name = name

    @cached_property
    def made(self) -> str:
        return new_secret()


def secret(name: str | None = None) -> Any:
    return Secret(name)


class Address:
    def __init__(self, entry: str, path: str) -> None:
        self.entry, self.path, self.module = entry, path, defined_in_book()


def defined_in_book() -> str:
    return str(sys._getframe(3).f_globals.get("__name__", ""))


def address(entry: str, path: str = "") -> Any:
    return Address(entry, path)


class Unique(str):
    """A text of its own from the moment it is written, so a book can send it, nest it and compare it."""

    pattern: str

    def __new__(cls, pattern: str) -> Unique:
        made = super().__new__(cls, pattern.format(new_secret()[4:14].lower()))
        made.pattern = pattern
        return made


def unique(pattern: str) -> Any:
    return Unique(pattern)


def renewed(default: Any) -> Any:
    """The default of a fixture, which Python makes once and each call takes anew."""
    if isinstance(default, Unique):
        return Unique(default.pattern)
    return Secret(None) if isinstance(default, Secret) and default.name is None else default


class WrongSecret:
    """An explicit non-matching secret value for negative auth journeys."""

    def __init__(self, label: str = "wrong-secret") -> None:
        self.label = label


wrong_secret = WrongSecret
