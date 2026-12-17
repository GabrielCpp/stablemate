"""The names a book imports from `ostler.book`."""

from __future__ import annotations

import sys
from collections.abc import Callable, Generator, Mapping, Sequence
from typing import Any, ClassVar, Literal

from ostler.servicebook.states import (
    Answer,
    From,
    Gives,
    GoesTo,
    Group,
    Impossible,
    InBrowser,
    InMemory,
    Logs,
    Matches,
    Newest,
    Nothing,
    OneOf,
    Option,
    Sends,
    Setting,
    Shows,
    Text,
    Whole,
    Writes,
)
from ostler.servicebook.supplied import address, secret, unique

type Kind = Literal["http", "page", "command", "event"]


def defined_in() -> str:
    return str(sys._getframe(2).f_globals.get("__name__", ""))


class Entry:
    def __init__(self, name: str, kind: Kind, *, address: str) -> None:
        self.name, self.kind, self.address = name, kind, address


class Service:
    def __init__(
        self,
        name: str, *,
        about: str,
        app: str | None = None,
        documentation: Sequence[str] = (),
        entries: Sequence[Entry] = (),
        ignore: Sequence[str] = (),
    ) -> None:
        if bool(app) == bool(documentation):
            raise ValueError(f"the book of {name} gives app or documentation, one of the two")
        self.name, self.about, self.app, self.ignore = name, about, app, tuple(ignore)
        self.documentation, self.entries = tuple(documentation), tuple(entries)


class Field:
    owner: type | None = None
    name = ""

    def __init__(
        self,
        type: Any,
        *,
        required: bool = True,
        least: float | None = None,
        most: float | None = None,
        one_of: Sequence[Any] = (),
    ) -> None:
        self.type, self.required = type, required
        self.least, self.most, self.one_of = least, most, tuple(one_of)

    def __set_name__(self, owner: type, name: str) -> None:
        self.owner, self.name = owner, name


class Opaque(Field):
    def __init__(self, type: Any = str, *, why: str = "") -> None:
        super().__init__(type)
        self.why = why


class Listed:
    def __init__(
        self, of: Any, *, order: str | None = None, newest_first: bool = False, most: int | None = None
    ) -> None:
        self.of, self.order, self.newest_first, self.most = of, order, newest_first, most


class Element:
    source: ClassVar[Any] = ""

    @classmethod
    def sentence(cls) -> str:
        return " ".join((cls.__doc__ or "").split())


class Record(Element):
    read_by: ClassVar[str | None] = None
    unique: ClassVar[tuple[Any, ...]] = ()

    def __init__(self, **known: Any) -> None:
        self.__dict__.update(known)

    @classmethod
    def fields(cls) -> dict[str, Field]:
        return {name: value for name, value in vars(cls).items() if isinstance(value, Field)}

    def known(self) -> dict[str, Any]:
        return {name: value for name, value in self.__dict__.items() if name in type(self).fields()}

    def __getattribute__(self, name: str) -> Any:
        found = super().__getattribute__(name)
        if isinstance(found, Field):
            raise AttributeError(f"the book does not know the {name} of this {type(self).__name__} yet")
        return found

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Record) or type(self) is not type(other):
            return False
        mine, theirs = self.known(), other.known()
        both = mine.keys() & theirs.keys()
        return bool(both) and all(mine[name] == theirs[name] for name in both)

    def __hash__(self) -> int:
        raise TypeError(f"{type(self).__name__} changes, so it has no hash")

    def __repr__(self) -> str:
        return f"{type(self).__name__}({', '.join(f'{k}={v!r}' for k, v in self.known().items())})"


class Records:
    """Every record the play knows of. Each change gives a new set and leaves the old one as it was."""

    def __init__(self, held: Sequence[Record] = (), touched: Sequence[Record] = ()) -> None:
        self.held, self.touched = tuple(held), tuple(touched)

    def all(self, of: type[Record], **fields: Any) -> list[Record]:
        return [
            one
            for one in self.held
            if type(one) is of and all(one.known().get(name) == value for name, value in fields.items())
        ]

    def get(self, of: type[Record], **fields: Any) -> Record | None:
        return next(iter(self.all(of, **fields)), None)

    def add(self, of: type[Record], **fields: Any) -> Records:
        new = of(**fields)
        return Records((*self.held, new), (*self.touched, new))

    def update(self, old: Record, **fields: Any) -> Records:
        new = type(old)(**{**old.known(), **fields})
        return Records((*(new if one is old else one for one in self.held),), (*self.touched, new))

    def remove(self, old: Record) -> Records:
        return Records((*(one for one in self.held if one is not old),), self.touched)


class Rule(Element):
    message: ClassVar[str] = ""

    def broken(self, records: Records, asked: Any) -> bool:
        raise NotImplementedError


class Action(Element):
    takes: ClassVar[Mapping[str, Field]] = {}
    rules: ClassVar[tuple[type[Rule], ...]] = ()

    def change(self, records: Records, asked: Any) -> Records:
        return records


class Request:
    def __init__(self, of: Any, actor: Any, sends: dict[str, Any]) -> None:
        self.of, self.actor, self.sends = of, actor, sends


class Askable(Element):
    """What an actor can ask for. The `by` a body gives is kept as `role`, so `by` stays the way to ask."""

    role: ClassVar[Any] = None

    def __init_subclass__(cls, **rest: Any) -> None:
        super().__init_subclass__(**rest)
        if "by" in cls.__dict__:
            cls.role = cls.__dict__["by"]
            del cls.by

    @classmethod
    def by(cls, actor: Any, /, **sends: Any) -> Any:
        return Request(cls, actor, sends)


class Operation(Askable):
    takes: ClassVar[Mapping[str, Any] | None] = None
    does: ClassVar[type[Action] | None] = None
    answers: ClassVar[tuple[Answer, ...]] = ()
    calls: ClassVar[tuple[Call, ...]] = ()
    needs: ClassVar[tuple[Grant, ...]] = ()

    @classmethod
    def fields(cls) -> dict[str, Field]:
        if cls.takes is not None:
            return {name: each for name, each in cls.takes.items() if isinstance(each, Field)}
        return dict(cls.does.takes) if cls.does else {}


class Endpoint(Operation):
    route: ClassVar[str] = ""


class Command(Operation):
    typed: ClassVar[str] = ""
    words: ClassVar[str] = ""
    settings: ClassVar[Mapping[str, Field]] = {}


class Heard(Operation):
    message: ClassVar[str] = ""
    comes_from: ClassVar[Any] = None
    within: ClassVar[str] = ""
    failed: ClassVar[Any] = None


class Ref:
    """Something another book declares, looked up when the play needs it."""

    def __init__(self, dependency: Dependency, name: str) -> None:
        self.dependency, self.name = dependency, name

    def __call__(self, **sends: Any) -> Any:
        return FixtureCall(self, sends)

    def by(self, actor: Any, /, **sends: Any) -> Any:
        return Request(self, actor, sends)


class Dependency:
    def __init__(self, book: str, *, settings: Sequence[str] = (), stood_in_by: str | None = None) -> None:
        self.book, self.settings, self.stood_in_by = book, tuple(settings), stood_in_by

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        return Ref(self, name)


class Unreachable:
    def __init__(self, dependency: Dependency) -> None:
        self.dependency = dependency


class Call:
    def __init__(
        self,
        dependency: Dependency,
        operation: str,
        *,
        sends: Mapping[str, Any] | None = None,
        refused: Mapping[Any, Answer] | None = None,
    ) -> None:
        self.dependency, self.operation = dependency, operation
        self.sends, self.refused = dict(sends or {}), dict(refused or {})


class Flag:
    def __init__(self, name: str, *, turned_by: Any) -> None:
        self.name, self.turned_by = name, turned_by


class Unseen:
    made: ClassVar[list[Unseen]] = []

    def __init__(self, of: Any, why: str, *, proven_in: str | None = None) -> None:
        self.of, self.why, self.proven_in, self.module = of, why, proven_in, defined_in()
        Unseen.made.append(self)


class Actor:
    def __init__(
        self, role: str, *, about: str = "", made_by: Any = None, signs_in: Any = None, told: Mapping[str, Any] | None = None
    ) -> None:
        self.about, self.role, self.made_by, self.signs_in, self.told = about, role, made_by, signs_in, dict(told or {})


class FixtureCall:
    def __init__(self, of: Any, sends: dict[str, Any]) -> None:
        self.of, self.sends = of, sends


type Steps = Generator[Any, Any, Any]


class Fixture:
    def __init__(self, record: Any, steps: Callable[..., Steps]) -> None:
        self.record, self.steps = record, steps
        self.__name__, self.__doc__, self.__module__ = str(getattr(steps, "__name__", "")), steps.__doc__, steps.__module__

    def __call__(self, **sends: Any) -> Any:
        return FixtureCall(self, sends)


def fixture(record: Any) -> Callable[[Callable[..., Steps]], Fixture]:
    return lambda steps: Fixture(record, steps)


class Journey(Element):
    def steps(self) -> Steps:
        raise NotImplementedError


class Promise(Element):
    kind: ClassVar[str] = ""

    def steps(self) -> Steps:
        raise NotImplementedError


class Until:
    def __init__(self, request: Request, shows: Callable[[Any], Any], within: str) -> None:
        self.request, self.shows, self.within = request, shows, within


def until(request: Any, shows: Callable[[Any], Any], *, within: str) -> Any:
    return Until(request, shows, within)


class Restart:
    def __init__(self, entry: str) -> None:
        self.entry = entry


def restart(entry: str) -> Any:
    return Restart(entry)


class Part:
    owner: type | None = None
    name = ""

    def __init__(
        self, role: str, name: str | None = None, *, lists: str | None = None, when: Any = None, inside: str = ""
    ) -> None:
        self.role, self.called, self.lists, self.when, self.inside = role, name, lists, when, inside

    def __set_name__(self, owner: type, name: str) -> None:
        self.owner, self.name = owner, name
        self.__name__ = name


class Screen(Askable):
    path: ClassVar[str] = ""
    others_see: ClassVar[Any] = None
    reads: ClassVar[tuple[Any, ...]] = ()

    @classmethod
    def parts(cls) -> dict[str, Part]:
        return {name: value for name, value in vars(cls).items() if isinstance(value, Part)}


class Interaction(Askable):
    on: ClassVar[Any] = None
    touches: ClassVar[Any] = ()
    sends: ClassVar[Any] = None
    leads_to: ClassVar[Any] = None


class Grant:
    def __init__(self, who: Any, *may: str) -> None:
        self.who, self.may = who, may


class Resource(Element):
    kind: ClassVar[str] = ""
    runs: ClassVar[str | None] = None
    sends_to: ClassVar[Mapping[str, Any]] = {}
    allows: ClassVar[tuple[Grant, ...]] = ()


class State(Element):
    where: ClassVar[Any] = None
    each: ClassVar[Any] = None
    copy_of: ClassVar[Any] = None
    permitted: ClassVar[tuple[str, ...]] = ()
    starts: ClassVar[str] = ""


__all__ = [
    "Action", "Actor", "Answer", "Call", "Command", "Dependency", "Endpoint", "Entry", "Field", "Flag", "From", "Gives",
    "GoesTo", "Grant", "Group", "Heard", "Impossible", "InBrowser", "InMemory", "Interaction", "Journey", "Listed", "Logs",
    "Matches", "Newest", "Nothing", "OneOf", "Opaque", "Option", "Part", "Promise", "Record", "Resource", "Rule", "Screen",
    "Sends", "Service", "Setting", "Shows", "State", "Text", "Unreachable", "Unseen", "Whole", "Writes", "address",
    "fixture", "restart", "secret", "unique", "until",
]
