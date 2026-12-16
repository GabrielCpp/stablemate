"""The feature folders of a book. A service designs one system per entry point, and `systems/<entry point>/<feature>/`
holds what one feature is: its calls, screens, events and journeys. Every class a module there defines is gathered, so
a book keeps no list of them."""

from __future__ import annotations

import importlib
import os
from typing import Any

from ostler.book.arrange import Arrange
from ostler.book.errors import BookError
from ostler.book.event import Event
from ostler.book.http import Endpoint
from ostler.book.journey import Journey
from ostler.book.platform import Resource, Runtime
from ostler.book.routing import Router
from ostler.book.screen import Interaction, Screen

FOLDER = "systems"

KINDS: dict[str, type] = {
    "endpoints": Endpoint, "screens": Screen, "interactions": Interaction, "journeys": Journey, "events": Event,
    "routers": Router, "runtimes": Runtime, "resources": Resource, "outside": Arrange,
}


def modules(folder: str, package: str) -> list[str]:
    """Every module under the book's `systems/`, in the order of its path."""
    found: list[str] = []
    for here, names, files in os.walk(os.path.join(folder, FOLDER)):
        names[:] = sorted(name for name in names if not name.startswith((".", "__")))
        inside = os.path.relpath(here, folder).split(os.sep)
        for part in inside:
            if not part.isidentifier():
                raise BookError(f"{here}: {part!r} is no Python name, and the modules in it import each other: write {part.replace('-', '_')!r}")
        found += [".".join([package, *inside, name.removesuffix(".py")]) for name in sorted(files)
                  if name.endswith(".py") and name != "__init__.py"]
    return found


class Systems:
    """What the modules under a book's `systems/` define, by the `Service` field each kind belongs to. A class another
    one there inherits from is a base and not an element. An outside event is gathered when a system hears it."""

    def __init__(self, package: str | None) -> None:
        if not package:
            raise BookError("Systems reads the book's folders from its package: give Systems(__package__) in service.py")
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
