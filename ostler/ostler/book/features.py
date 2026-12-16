"""The feature folders of a book: every folder that is not the shared model, the stack or the decisions. One holds what
the feature is: its calls, screens, events and journeys. Every class a module there defines is gathered, so a book
keeps no list of them."""

from __future__ import annotations

import importlib
import os
from collections.abc import Iterator
from typing import Any

from ostler.book.arrange import Arrange
from ostler.book.errors import BookError
from ostler.book.event import Event
from ostler.book.http import Endpoint
from ostler.book.journey import Journey
from ostler.book.platform import Resource, Runtime
from ostler.book.routing import Router
from ostler.book.screen import Interaction, Screen

SHARED = ("model", "decisions", "stack", "ops")
UNGATHERED = ("service.py", "health.py")

KINDS: dict[str, type] = {
    "endpoints": Endpoint, "screens": Screen, "interactions": Interaction, "journeys": Journey, "events": Event,
    "routers": Router, "runtimes": Runtime, "resources": Resource, "outside": Arrange,
}


def walked(folder: str) -> Iterator[tuple[str, list[str], list[str]]]:
    """The book's root and its feature folders, each with the folders and files it holds. A folder with a `service.py`
    of its own is another book."""
    for here, names, files in os.walk(folder):
        yield here, list(names), sorted(files)
        names[:] = sorted(name for name in names if not name.startswith((".", "__")) and name not in SHARED
                          and not os.path.exists(os.path.join(here, name, "service.py")))


def modules(folder: str, package: str) -> list[str]:
    """Every module a feature may sit in, in the order of its path."""
    found: list[str] = []
    for here, _, files in walked(folder):
        inside = [] if here == folder else os.path.relpath(here, folder).split(os.sep)
        files = [name for name in files if name.endswith(".py") and not name.startswith("__") and (inside or name not in UNGATHERED)]
        for part in inside if files else []:
            if not part.isidentifier():
                raise BookError(f"{here}: {part!r} is no Python name, and the modules in it import each other: write {part.replace('-', '_')!r}")
        found += [".".join([package, *inside, name.removesuffix(".py")]) for name in files]
    return found


class Features:
    """What the modules of a book's feature folders define, by the `Service` field each kind belongs to. A class another
    one there inherits from is a base and not an element. An outside event is gathered when one of them hears it."""

    def __init__(self, package: str | None) -> None:
        if not package:
            raise BookError("Features reads the book's folders from its package: give Features(__package__) in service.py")
        folder = next(iter(importlib.import_module(package).__path__))
        classes: dict[type, None] = {}
        for name in modules(folder, package):
            loaded = importlib.import_module(name)
            classes.update({value: None for value in vars(loaded).values() if isinstance(value, type) and value.__module__ == name})
        bases = {base for cls in classes for base in cls.__mro__[1:]}
        self.held: dict[str, tuple[Any, ...]] = {
            field: tuple(cls for cls in classes if issubclass(cls, kind) and cls not in bases
                         and (kind is not Arrange or getattr(cls, "heard", None) is not None))
            for field, kind in KINDS.items()
        }
