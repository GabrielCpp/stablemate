"""Outcomes and storage place markers returned by book `result()` functions."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

UNREACHABLE = "unreachable"


def is_unreachable(value: Any) -> bool:
    return isinstance(value, type) and bool(value.__dict__.get("_unreachable_marker", False))


def said(value: Any) -> str:
    if is_unreachable(value):
        return UNREACHABLE
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{name}: {said(each)}" for name, each in value.items()) + "}"
    if isinstance(value, Outcome):
        return str(value)
    raw = getattr(value, "__dict__", None)
    if isinstance(raw, dict) and "group" in raw and "name" in raw:
        return str(raw["name"])
    if getattr(type(value), "owner", "") is None and value.owner:
        return f"{value.owner.__name__}.{value.name}"
    return str(getattr(value, "__name__", value))


def told(fields: dict[str, Any]) -> str:
    return ", ".join(f"{name} {said(value)}" for name, value in fields.items())


class InMemory:
    """The memory of a program, which loses what it holds when the program stops."""

    def __init__(self, program: Any) -> None:
        self.program = program

    def __str__(self) -> str:
        return f"the memory of {said(self.program)}"


def held_in(state: Any) -> tuple[Any, ...]:
    """Every place a state is kept in."""
    where = getattr(state, "where", None)
    return () if where is None else where if isinstance(where, tuple) else (where,)


class InBrowser:
    """A place in the reader's browser."""

    def __init__(self, place: str) -> None:
        self.place = place

    def __str__(self) -> str:
        return f"{self.place} in the browser"


class Outcome:
    """One thing that comes out. Its fields read as attributes, and a field it was not given is refused."""

    verb = ""

    def __init__(self, *given: Any, **fields: Any) -> None:
        self.given, self.fields = given, fields

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_") or name in ("given", "fields"):
            raise AttributeError(name)
        if name not in self.fields:
            raise ValueError(f"'{self}' has no {name}")
        return self.fields[name]

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Outcome) and str(self) == str(other)

    def __hash__(self) -> int:
        return hash(str(self))

    def __str__(self) -> str:
        rest = told(self.fields)
        return " ".join(part for part in (self.verb, ", ".join(said(each) for each in self.given), f"({rest})" if rest else "") if part)


class Answer(Outcome):
    """What a caller gets back."""

    def __init__(
        self,
        code: int | str,
        shape: Any = None,
        *,
        name: str | None = None,
        when: Mapping[str, Any] | None = None,
        refuses: Any = None,
        files: Mapping[str, Any] | None = None,
        stays_open: bool = False,
        headers: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
        **fields: Any,
    ) -> None:
        runs = ("keeps running",) if stays_open else ()
        super().__init__(code, *(() if shape is None else (shape,)), *runs, **fields)
        self.code, self.shape, self.case_name, self.when = code, shape, name, dict(when or {})
        self.refuses, self.files, self.stays_open = refuses, dict(files or {}), stays_open
        self.beside = {k.lower(): value for k, value in {**(headers or {}), **(metadata or {})}.items()}


class Shows(Outcome):
    """The parts of a screen a person then sees."""

    verb = "shows"

    def __init__(self, *given: Any, hides: Sequence[Any] = (), **fields: Any) -> None:
        super().__init__(*given, **fields)
        self.hides = tuple(hides)


class GoesTo(Outcome):
    """Another screen opens."""

    verb = "goes to"


class Gives(Outcome):
    """What an action hands up to what asked for it, by a name."""

    def __init__(self, name: str, **fields: Any) -> None:
        super().__init__(name, **fields)
        self.called = name


class Logs(Outcome):
    """A line in the log of the program."""

    verb = "logs"


class Writes(Outcome):
    """Something a state holds moves to another of the states it permits."""

    verb = "writes"

    def __init__(self, state: Any, now: str) -> None:
        super().__init__(state, now)
        self.state, self.now = state, now


class Sends(Outcome):
    """A message or a call leaves for another element."""

    verb = "sends"


class Nothing(Outcome):
    """Nothing changes and nobody is told, with why."""

    verb = "does nothing:"


class Impossible(Outcome):
    """These values never meet, with why."""

    verb = "impossible:"
