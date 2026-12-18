"""The values a book leaves to the run: a secret of the stack, the address of an entry, a value made new each time."""

from __future__ import annotations

import sys
from typing import Any


class Secret:
    def __init__(self, name: str | None) -> None:
        self.name = name


def secret(name: str | None = None) -> Any:
    return Secret(name)


class Address:
    def __init__(self, entry: str, path: str) -> None:
        self.entry, self.path, self.module = entry, path, defined_in_book()


def defined_in_book() -> str:
    return str(sys._getframe(3).f_globals.get("__name__", ""))


def address(entry: str, path: str = "") -> Any:
    return Address(entry, path)


class Unique:
    def __init__(self, pattern: str) -> None:
        self.pattern = pattern


def unique(pattern: str) -> Any:
    return Unique(pattern)


class WrongSecret:
    """An explicit non-matching secret value for negative auth journeys."""

    def __init__(self, label: str = "wrong-secret") -> None:
        self.label = label


wrong_secret = WrongSecret
