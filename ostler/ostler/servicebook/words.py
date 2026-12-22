"""The names a book imports from `ostler.book`."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, ClassVar, Generic, Literal, TypeVar

from ostler.servicebook.conditions import States, Validate
from ostler.servicebook.gestures import Accept, Dismiss, Hover, Upload
from ostler.servicebook.keys import Paste, Press
from ostler.servicebook.placing import Above, LeftOf, Over
from ostler.servicebook.proving import (
    Steps, clear, fixture, later, restart, seed, signed_in_again, start, step, stop, turned, typed, until,
)
from ostler.servicebook.states import (
    Answer,
    Carries,
    Condition,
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
from ostler.servicebook.supplied import address, secret, unique, wrong_secret
from ostler.servicebook.surfaces import (
    Actor,
    Call,
    Dependency,
    Element,
    Environment,
    Flag,
    Grant,
    Image,
    Ref as Ref,
    Request,
    Resource,
    State,
    Unreachable,
    Unseen,
    Viewport,
    derived,
)

TRecord = TypeVar("TRecord")
TState = TypeVar("TState")
TMost = TypeVar("TMost")

CURRENT_FORMAT = 1
type Kind = Literal["http", "grpc", "page", "mobile", "desktop", "command", "event", "clock", "files"]
_UNSET = object()


class Basic:
    """HTTP Basic, made of two values an actor is told."""

    def __init__(self, user: str, password: str) -> None:
        self.user, self.password = user, password


class Entry:
    def __init__(self, name: str, kind: Kind, *, address: str, proof: Basic | None = None) -> None:
        self.name, self.kind, self.address, self.proof = name, kind, address, proof


class Service:
    def __init__(
        self,
        name: str, *,
        format: int = 0,
        about: str,
        app: str | None = None,
        documentation: Sequence[str] = (),
        stood_in_by: str | None = None,
        entries: Sequence[Entry] = (),
        environments: Sequence[Any] = (),
        ignore: Sequence[str] = (),
    ) -> None:
        if bool(app) == bool(documentation):
            raise ValueError(f"the book of {name} gives app or documentation, one of the two")
        self.name, self.format, self.about, self.app = name, format, about, app
        self.stood_in_by, self.ignore = stood_in_by, tuple(ignore)
        self.documentation, self.entries, self.environments = tuple(documentation), tuple(entries), tuple(environments)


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
        example: Any = None,
        code: str | Sequence[str] = (),
    ) -> None:
        self.type, self.required = type, required
        self.least, self.most, self.one_of, self.example = least, most, tuple(one_of), example
        self.code = (code,) if isinstance(code, str) else tuple(code)

    def __set_name__(self, owner: type, name: str) -> None:
        self.owner, self.name = owner, name


class Opaque(Field):
    def __init__(self, type: Any = str, *, why: str = "") -> None:
        super().__init__(type)
        self.why = why


class Listed(Generic[TRecord, TState, TMost]):
    def __init__(
        self,
        of: Any,
        state: Any = None,
        *,
        required: bool = True,
        least: int | None = None,
        most: int | None = None,
        order: str | None = None,
        newest_first: bool = False,
        page: str | None = None,
    ) -> None:
        self.of, self.state, self.required, self.least, self.most = of, state, required, least, most
        self.order, self.newest_first, self.page = order, newest_first, page

    def __str__(self) -> str:
        name = getattr(self.of, "__name__", str(self.of))
        extras: list[str] = []
        if self.most is not None:
            extras.append(f"at most {self.most}")
        if self.newest_first:
            extras.append("newest first")
        return f"list of {name}" + (f" ({', '.join(extras)})" if extras else "")


class Record(Element):
    state: ClassVar[States | None] = None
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


class Askable(Element):
    """What an actor can ask for. The `by` a body gives is kept as `role`, so `by` stays the way to ask."""

    role: ClassVar[Any] = None
    entry: ClassVar[Any] = None

    def __init_subclass__(cls, *, by: Any = None, **rest: Any) -> None:
        super().__init_subclass__(**rest)
        if by is not None:
            cls.role = by
        elif "by" in cls.__dict__:
            cls.role = cls.__dict__["by"]
            del cls.by

    if TYPE_CHECKING:
        by: ClassVar[Any]
    else:

        @classmethod
        def by(cls, actor: Any, /, *, expect: Any = None, **sends: Any) -> Any:
            return Request(cls, actor, sends, expect=expect)


class Operation(Askable):
    takes: ClassVar[Mapping[str, Any] | None] = None
    does: ClassVar[type[Action] | None] = None
    answers: ClassVar[tuple[Answer, ...]] = ()
    calls: ClassVar[tuple[Call, ...]] = ()
    needs: ClassVar[tuple[Any, ...]] = ()

    @classmethod
    def fields(cls) -> dict[str, Field]:
        if cls.takes is not None:
            return {name: each for name, each in cls.takes.items() if isinstance(each, Field)}
        return dict(cls.does.takes) if cls.does else {}


class Endpoint(Operation):
    route: ClassVar[str] = ""
    headers: ClassVar[Mapping[str, Any]] = {}
    body: ClassVar[Any] = None


class Rpc(Operation):
    method: ClassVar[str] = ""
    metadata: ClassVar[Mapping[str, Any]] = {}
    streaming: ClassVar[Literal["server", "client", "both"] | None] = None


class Command(Operation):
    typed: ClassVar[str] = ""
    words: Any = ""
    settings: ClassVar[Mapping[str, Field]] = {}
    principal: ClassVar[Any] = None


class Heard(Operation):
    message: ClassVar[str] = ""
    comes_from: ClassVar[Any] = None
    within: ClassVar[str] = ""
    failed: ClassVar[Any] = None


class Tick(Operation):
    every: ClassVar[str] = ""
    within: ClassVar[str] = ""


class Journey(Element):
    manual: ClassVar[str] = ""
    starts_empty: ClassVar[bool] = False

    def steps(self) -> Steps:
        raise NotImplementedError


class Promise(Element):
    kind: ClassVar[str] = ""

    def steps(self) -> Steps:
        raise NotImplementedError


class Part:
    owner: type | None = None
    name = ""

    def __init__(
        self,
        role: str,
        name: str | None = None,
        *,
        lists: str | None = None,
        when: Any = None,
        inside: Any = None,
        code: str | Sequence[str] = (),
    ) -> None:
        self.role, self.called, self.lists, self.when, self.inside = role, name, lists, when, inside
        self.code = (code,) if isinstance(code, str) else tuple(code)

    def __set_name__(self, owner: type, name: str) -> None:
        if self.owner is None:
            self.owner, self.name = owner, name
            self.__name__ = name


class Frame(Askable):
    reads: ClassVar[tuple[Any, ...]] = ()
    actor: Any = None

    @classmethod
    def parts(cls) -> dict[str, Part]:
        return {name: value for name, value in vars(cls).items() if isinstance(value, Part)}


class Screen(Askable):
    path: ClassVar[str] = ""
    others_see: ClassVar[Any] = None
    frame: ClassVar[Any] = _UNSET
    reads: ClassVar[tuple[Any, ...]] = ()
    viewport: ClassVar[Viewport | None] = None
    actor: Any = None

    @classmethod
    def parts(cls) -> dict[str, Part]:
        return {name: value for name, value in vars(cls).items() if isinstance(value, Part)}


class Interaction(Askable):
    on: ClassVar[Any] = None
    touches: ClassVar[Any] = ()
    takes: ClassVar[Mapping[str, Any]] = {}
    sends: Any = None
    leads_to: ClassVar[Any] = None
    code: ClassVar[Any] = ()
    viewport: ClassVar[Viewport | None] = None


__all__ = [
    "Above", "Accept", "Action", "Actor", "Answer", "CURRENT_FORMAT", "Call", "Carries", "Command", "Condition",
    "Dependency", "Dismiss", "Endpoint", "Entry", "Environment", "Field", "Flag", "Frame", "From", "Gives", "GoesTo",
    "Grant", "Group", "Heard", "Hover", "Image", "Impossible", "InBrowser", "InMemory", "Interaction", "Journey", "LeftOf",
    "Listed", "Logs", "Matches", "Newest", "Nothing", "OneOf", "Opaque", "Option", "Over", "Part", "Paste", "Press",
    "Promise", "Record", "Resource", "Rpc", "Rule", "Screen", "Sends", "Service", "Setting", "Shows", "State", "States",
    "Text", "Tick", "Unreachable", "Unseen", "Upload", "Validate", "Viewport", "Whole", "Writes", "address", "clear",
    "derived", "fixture", "later", "restart", "secret", "seed", "signed_in_again", "start", "step", "stop", "turned",
    "typed", "unique", "until", "wrong_secret",
]
