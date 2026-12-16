"""Where each definition of a book sorted by kind belongs in one sorted by feature. The proposal is a first draft: the
names of the calls and the code that reads each part decide it, and whoever runs the migration corrects it."""

from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ostler.book import decisions
from ostler.book.command import Command
from ostler.book.features import KINDS, SHARED
from ostler.book.journey import Journey
from ostler.book.relocate import Module, Origin, Tree, used
from ostler.book.screen import Interaction, Screen

if TYPE_CHECKING:
    from ostler.book.service import Service

FEATURE_FILES = ("endpoint.py", "screen.py", "command.py", "event.py", "interactions.py", "journeys.py")
STACK = ("ops", "stack")

Place = tuple[str, ...]


def snake(name: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()


def elements(service: Service[Any]) -> dict[type, str]:
    """Every element the service lists, by the `Service` field that lists it."""
    return {cls: field for field in KINDS for cls in getattr(service, field)}


def place_of(cls: Any) -> tuple[Place, str] | None:
    """The feature folder and file of a call, a screen or a happening. A person corrects it in the plan."""
    if issubclass(cls, Command):
        words = [snake(re.sub(r"\W+", "_", w).strip("_")) for w in cls.argv if isinstance(w, str) and not w.startswith("-")]
        return (snake(re.sub(r"\W+", "_", cls.program)), "_".join(words) or "usage"), "command.py"
    if issubclass(cls, Interaction):
        return place_of(cls.screen) if cls.screen is not None else None
    if issubclass(cls, Screen):
        return (snake(re.sub(r"\W+", "_", getattr(cls, "host", "") or "web")), snake(cls.__name__)), "screen.py"
    if issubclass(cls, KINDS["endpoints"]):
        return (snake(re.sub(r"\W+", "_", getattr(cls, "host", "") or "api")), snake(cls.__name__)), "endpoint.py"
    if issubclass(cls, KINDS["outside"]) and cls.carries is not None:
        return ("handler", snake(cls.carries.__name__)), "event.py"
    return None


def shared(places: list[Place]) -> Place:
    """The lowest folder that holds all of them."""
    common = os.path.commonprefix(places)
    return tuple(common)


@dataclass
class Proposal:
    """Where each definition of the book goes. A part goes with what uses it: beside the one feature that reads it, or in
    the lowest folder above all of them. What the model, `service.py` or a surface reads stays where it is."""

    service: Service[Any]
    module: str
    tree: Tree
    homes: dict[Origin, tuple[Place, str] | None] = field(default_factory=dict)
    readers: dict[Origin, set[Origin]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.kinds = {Origin(cls.__module__, cls.__name__): cls for cls in elements(self.service)}
        self.own = {name: m for name, m in self.tree.modules.items() if name == self.module or name.startswith(self.module + ".")}
        self.sorted = {at[0] for module in self.own.values() if len(at := module.path.relative_to(self.folder).parts) > 1 and at[-1] in FEATURE_FILES}
        for module in self.own.values():
            for name, statement in module.definitions.items():
                if self._register(module, statement):
                    continue
                for read in used(statement):
                    at = self.tree.origin(module.imports.get(read, Origin(module.name, read)))
                    if at.name and at != Origin(module.name, name):
                        self.readers.setdefault(at, set()).add(Origin(module.name, name))
        for origin, cls in self.kinds.items():
            if not issubclass(cls, Journey) and self._movable(origin.module):
                self.homes[origin] = place_of(cls)
        for origin, cls in self.kinds.items():
            if issubclass(cls, Journey) and self._movable(origin.module):
                self.homes[origin] = self._journey(origin)

    def _register(self, module: Module, statement: ast.stmt) -> bool:
        """Whether a statement only lists elements, as `ALL = (ReadEvents,)` does."""
        value = getattr(statement, "value", None)
        if not isinstance(value, (ast.Tuple, ast.List)) or not value.elts:
            return False
        names = [e.id for e in value.elts if isinstance(e, ast.Name)]
        return len(names) == len(value.elts) and all(
            self.tree.origin(module.imports.get(n, Origin(module.name, n))) in self.kinds for n in names)

    def _movable(self, module: str) -> bool:
        inside = module.removeprefix(self.module).strip(".").split(".")
        held = self.own.get(module)
        return held is not None and inside[0] not in SHARED and inside[0] not in self.sorted and (len(inside) > 1 or held.path.parent != self.folder or self._only_elements(held))

    def _only_elements(self, module: Module) -> bool:
        """A module at the book's root that holds elements, as `commands.py` does, and not a surface or a cast."""
        return any(Origin(module.name, name) in self.kinds for name in module.definitions)

    @property
    def folder(self) -> Path:
        return self.tree.root.joinpath(*self.module.split("."))

    def _journey(self, origin: Origin) -> tuple[Place, str] | None:
        """A journey sits with the screen it passes through, or with its last call when it passes through none."""
        module = self.own[origin.module]
        read = [self.tree.origin(module.imports[n]) for n in _in_order(module.definitions[origin.name]) if n in module.imports]
        calls = [at for at in read if at in self.homes and self.homes[at] is not None]
        seen = [at for at in calls if issubclass(self.kinds[at], (Screen, Interaction))]
        home = self.homes[(seen or calls)[-1]] if calls else None
        return (home[0], "journeys.py") if home else None

    def _part(self, origin: Origin, above: frozenset[Origin] = frozenset()) -> tuple[Place, str] | None:
        if origin in self.homes:
            return self.homes[origin]
        if not self._movable(origin.module) or origin in above:
            return None
        readers = self.readers.get(origin, set())
        places = [self._part(reader, above | {origin}) for reader in readers if reader not in above]
        held = [place[0] for place in places if place is not None]
        folder = shared(held) if held and len(held) == len(places) else ()
        name = self.own[origin.module].path.name
        if folder and name == "__init__.py":
            name = "shapes.py"
        home = (folder, self._file(folder, name, origin)) if folder else None
        if not above:
            self.homes[origin] = home
        return home

    def _file(self, folder: Place, name: str, origin: Origin) -> str:
        """The file a part goes into: its reader's own when they share a module today, else one of its old name."""
        for reader in self.readers.get(origin, set()):
            home = self.homes.get(reader)
            if reader.module == origin.module and home is not None and home[0] == folder:
                return home[1]
        return "fixtures.py" if "fixtures" in origin.module.split(".") else name

    def rows(self) -> list[tuple[str, str]]:
        """The moves. A book with one way in has no folder for it: its features sit at the root."""
        entries = {home[0][0] for home in self.homes.values() if home is not None}
        self.above = 1 if len(entries | self.sorted) == 1 else 0
        out: list[tuple[str, str]] = []
        for module in self.own.values():
            for name, statement in module.definitions.items():
                home = None if self._register(module, statement) else self._part(Origin(module.name, name))
                if home is not None:
                    out.append((f"{self._shown(module.path)}::{name}", self._target(home)))
        for decision in decisions.load(self.module):
            path = Path(decision.path)
            if path.parent != self.folder / "decisions":
                continue
            named = {home[0] for origin, home in self.homes.items() if home is not None and origin.name in decision.elements}
            if folder := shared(sorted(named)):
                out.append((self._shown(path), "/".join([*folder[self.above:], "decisions", path.name])))
        if (self.folder / STACK[0] / "stack.yml").is_file():
            out.append(STACK)
        return out

    def _target(self, home: tuple[Place, str]) -> str:
        """The path a part goes to. A file at the root cannot take the name of a folder that is there."""
        place, name = home[0][self.above:], home[1]
        if not place and (self.folder / name.removesuffix(".py")).is_dir():
            name = f"shared_{name}"
        return "/".join([*place, name])

    def _shown(self, path: Path) -> str:
        return path.relative_to(self.folder).as_posix()


def _in_order(statement: ast.stmt) -> list[str]:
    names = [node for node in ast.walk(statement) if isinstance(node, ast.Name)]
    return [node.id for node in sorted(names, key=lambda n: (n.lineno, n.col_offset))]
