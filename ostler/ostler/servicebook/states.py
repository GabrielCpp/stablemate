"""What can vary in an element of a book, and what can come out of it."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from inspect import signature
from typing import Any

MISSING, EMPTY, GIVEN, ANSWERED = "missing", "empty", "given", "answered"


class Value:
    """One value of one group. It compares with the names its group declares, and refuses any other."""

    def __init__(self, group: Group, name: str) -> None:
        self.group, self.name = group, name

    @property
    def samples(self) -> tuple[str, ...]:
        return self.group.samples.get(self.name, ())

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Value):
            return self.name == other.name
        if isinstance(other, str) and other in self.group.names:
            return self.name == other
        raise ValueError(f"{self.group.name} is compared with {other!r}, and it is one of: {', '.join(self.group.names)}")

    def __hash__(self) -> int:
        return hash(self.name)

    def __bool__(self) -> bool:
        raise ValueError(f"{self.group.name} is read as true or false: compare it with one of {', '.join(self.group.names)}")

    def __str__(self) -> str:
        return self.samples[0] if self.samples else f"<{self.group.name}>"


class Group:
    """What can vary, as the few named values that behave apart. The first name is the normal one."""

    name = ""

    def __init__(self, *names: str, of: Any = None, alone: str = "", code: str | Sequence[str] = ()) -> None:
        self.names, self.of, self.alone = names, of, alone
        self.code = (code,) if isinstance(code, str) else tuple(code)
        self.samples: dict[str, tuple[str, ...]] = {}
        self.failures: tuple[str, ...] = ()

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name

    @property
    def links(self) -> tuple[Any, ...]:
        """Every element this follows."""
        return () if self.of is None else (self.of,)

    def values(self) -> list[Value]:
        return [Value(self, name) for name in self.names]

    def meets(self, given: Any) -> set[str]:
        """The names a value given by a caller may go by. None is a value left out."""
        if given is None:
            return {MISSING if MISSING in self.names else self.names[0]}
        return {given} if given in self.names else {self.names[0]}


class OneOf(Group):
    """A closed set of named values, the normal one first."""


class Newest(Group):
    """The newest records a state holds, cut at a limit, or one of the ways they cannot be read."""

    def __init__(self, state: Any, *lost: str, most: int, code: str | Sequence[str] = ()) -> None:
        super().__init__("some", "none", str(most), f"{most + 1}, the oldest cut", *lost, of=state, code=code)
        self.most, self.failures = most, lost


class Text(Group):
    """Words of any kind. Only these differences between two texts count, and any other text is `given`."""

    def __init__(self, *, longest: int | None = None, of: Any = None, alone: str = "", code: str | Sequence[str] = ()) -> None:
        sized = () if longest is None else ("longest", "too long")
        super().__init__(GIVEN, EMPTY, *sized, of=of, alone=alone, code=code)
        self.longest = longest
        if longest is not None:
            self.samples = {"longest": (f"{longest} characters",), "too long": (f"{longest + 1} characters",)}

    def meets(self, given: Any) -> set[str]:
        if given is None or given == "":
            return {EMPTY}
        if self.longest is None or len(str(given)) < self.longest:
            return {GIVEN}
        return {"longest" if len(str(given)) == self.longest else "too long"}


class Whole(Group):
    """A whole number between two limits, tried at each limit and one step past it."""

    def __init__(self, *, least: int, most: int, of: Any = None, alone: str = "", code: str | Sequence[str] = ()) -> None:
        super().__init__(GIVEN, "too low", "too high", "not a number", of=of, alone=alone, code=code)
        self.least, self.most = least, most
        self.samples = {GIVEN: (str(least), str(most)), "too low": (str(least - 1),), "too high": (str(most + 1),)}

    def meets(self, given: Any) -> set[str]:
        if given is None:
            return super().meets(given)
        try:
            number = int(given)
        except ValueError:
            return {"not a number"}
        return {"too low" if number < self.least else "too high" if number > self.most else GIVEN}


class Matches(Group):
    """A filter on one field of a list that is cut at a limit. With a default, it is normally left out."""

    def __init__(self, field: Any, *, default: str | None = None, code: str | Sequence[str] = ()) -> None:
        left_out = () if default is None else (default,)
        super().__init__(*left_out, "in the list", "only past the cut", "nowhere", of=field.owner, code=code)
        self.default = default

    def meets(self, given: Any) -> set[str]:
        return {self.default} if given is None and self.default else {*self.names} - {self.default}


class Typed(Group):
    """A group the caller gives by name, and can leave out."""

    def __init__(
        self, typed: str, group: Group | None = None, *,
        default: str | None = None, of: Any = None, code: str | Sequence[str] = (),
    ) -> None:
        inner = group or Text(of=of)
        names = list(dict.fromkeys((*inner.names, MISSING, EMPTY)))
        if default is not None:
            names.remove(MISSING)
            names.insert(0, MISSING)
        super().__init__(*names, of=inner.of if of is None else of, alone=inner.alone or f"the caller gives {typed}", code=code or inner.code)
        self.typed, self.default, self.samples, self.inner = typed, default, inner.samples, inner

    def meets(self, given: Any) -> set[str]:
        if given is None:
            return {MISSING}
        return {EMPTY} if given == "" else self.inner.meets(given) & {*self.names} or {self.names[0]}


class Option(Typed):
    """An option of a command."""


class Setting(Typed):
    """A variable of the environment a program starts in."""


class From:
    """What the layer below gives: one of the states it permits, the outcome of an element, or a way neither comes."""

    name = ""

    def __init__(self, element: Any, *lost: str, code: str | Sequence[str] = ()) -> None:
        permitted = vars(element).get("permitted") if isinstance(element, type) else None
        self.state, self.element = permitted is not None, element
        self.lost = Group(*((ANSWERED,) if permitted is None else permitted), *lost, of=element, code=code)
        self.code, self.of, self.lost.failures = self.lost.code, element, lost

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = self.lost.name = name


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


def said(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, Value):
        return value.name
    if isinstance(value, dict):
        return "{" + ", ".join(f"{name}: {said(each)}" for name, each in value.items()) + "}"
    if getattr(type(value), "owner", "") is None and value.owner:
        return f"{value.owner.__name__}.{value.name}"
    return str(getattr(value, "__name__", value))


def told(fields: dict[str, Any]) -> str:
    return ", ".join(f"{name} {said(value)}" for name, value in fields.items())


class Outcome:
    """One thing that comes out. Its fields read as attributes, and a field it was not given is refused."""

    verb = ""

    def __init__(self, *given: Any, **fields: Any) -> None:
        self.given, self.fields = given, fields

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__") or name in ("given", "fields"):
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
        when: Mapping[str, Any] | None = None,
        refuses: Any = None,
        stays_open: bool = False,
        headers: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
        **fields: Any,
    ) -> None:
        runs = ("keeps running",) if stays_open else ()
        super().__init__(code, *(() if shape is None else (shape,)), *runs, **fields)
        self.code, self.shape, self.when = code, shape, dict(when or {})
        self.refuses, self.stays_open = refuses, stays_open
        self.beside = {name.lower(): value for name, value in {**(headers or {}), **(metadata or {})}.items()}


class Shows(Outcome):
    """The parts of a screen a person then sees."""

    verb = "shows"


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


def declared(element: Any) -> dict[str, Group | From]:
    """What an element says can vary, in the order it is written, its parents' first."""
    found: dict[str, Group | From] = {}
    for each in reversed(getattr(element, "__mro__", ())):
        found |= {name: value for name, value in vars(each).items() if isinstance(value, (Group, From))}
    return found


def mismatch(element: Any) -> str | None:
    """Why `result` cannot be called with what the element declares, or None."""
    result = getattr(element, "result", None)
    if result is None:
        return "declares what can vary and has no result" if declared(element) else None
    takes, has = set(signature(result).parameters), set(declared(element))
    if takes - has:
        return f"has a result that takes {', '.join(sorted(takes - has))}, which it does not declare"
    if has - takes:
        return f"declares {', '.join(sorted(has - takes))}, which its result does not take"
    return None
