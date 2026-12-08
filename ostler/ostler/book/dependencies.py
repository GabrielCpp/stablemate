"""What a book says an app depends on: the flags, event streams and HTTP services it names, how an environment binds
each one, the requests an action makes of a service, and the journey steps that set a dependency."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ostler.book.cast import SOLE, Actor
from ostler.book.errors import BookError


@dataclass(frozen=True)
class Flag:
    """A feature flag. `values` are the values it can take, the last being what a user the flag service has never heard of reads.
    `settings` maps each part of the app that reads it to the app setting that holds the flag service's address.
    `book` optionally names the module of the third-party book that models the flag service."""

    key: str
    values: tuple[str, ...]
    settings: dict[str, str] = field(default_factory=dict)
    book: str = ""

    def __hash__(self) -> int:
        return hash(("flag", self.key))

    @property
    def default(self) -> str:
        return self.values[-1]

    def __str__(self) -> str:
        return self.key


@dataclass(frozen=True)
class EventStream:
    """An event stream the app consumes or publishes on: the source its events carry and the setting per part that holds its address."""

    name: str
    source: str
    settings: dict[str, str] = field(default_factory=dict)

    def __hash__(self) -> int:
        return hash(("stream", self.name))

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class HttpService:
    """An HTTP or gRPC service the app calls: another product book (`host` or `book`) or a third-party book (`book`),
    plus the optional setting per part that holds its address."""

    name: str
    settings: dict[str, str] = field(default_factory=dict)
    host: str = ""
    book: str = ""

    def __hash__(self) -> int:
        return hash(("service", self.name))

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class CliService:
    """A command-line program this book invokes: another product CLI book or a third-party CLI book."""

    name: str
    program: str = ""
    book: str = ""

    def __post_init__(self) -> None:
        if not self.program:
            object.__setattr__(self, "program", self.name)

    def __hash__(self) -> int:
        return hash(("cli", self.name))

    def __str__(self) -> str:
        return self.name


Dependency = Flag | EventStream | HttpService | CliService


@dataclass(frozen=True)
class Request:
    """One HTTP request an action or endpoint makes of a service: its method and path, and the body fields the book names."""

    service: HttpService
    method: str
    path: str
    fields: dict[str, Any] = field(default_factory=dict)

    def __hash__(self) -> int:
        return hash((self.service, self.method, self.path))


@dataclass(frozen=True)
class RpcCall:
    """One gRPC call an action or endpoint makes of a service, named as `package.Service/Method`."""

    service: HttpService
    rpc: str

    def __post_init__(self) -> None:
        svc, _, called = self.rpc.partition("/")
        if not svc or not called or "/" in called:
            raise BookError(f"RpcCall rpc is written package.Service/Method, not {self.rpc!r}")

    def __str__(self) -> str:
        return f"{self.service} {self.rpc}"


@dataclass(frozen=True)
class Invoke:
    """One CLI command invocation an action, endpoint or command makes of a `CliService`."""

    service: CliService
    words: tuple[str, ...] = ()

    def __init__(self, service: CliService, *words: str) -> None:
        object.__setattr__(self, "service", service)
        object.__setattr__(self, "words", tuple(words))

    def __str__(self) -> str:
        return " ".join((self.service.program, *self.words))


Call = Request | RpcCall | Invoke


@dataclass(frozen=True)
class StandIn:
    """An environment binds a dependency to the local stand-in ostler runs."""


@dataclass(frozen=True)
class AppFlags:
    """An environment leaves its flags to the app's own flag service, which the book's arrangements set. The model holds
    the value each step set, so a play judges every gate on that value and observes no flag read. `sets` is the book's
    `Arrange` class a `SetFlag` step performs with a `FlagGiven`."""

    sets: type[Any] | None = None


@dataclass(frozen=True)
class FlagGiven:
    """What an `AppFlags` arrangement sets: the flag, the user the app knows, and the value."""

    flag: Flag
    user: str
    value: str


@dataclass(frozen=True)
class Vendor:
    """An environment binds an HTTP service to the vendor at this address."""

    url: str


@dataclass(frozen=True)
class LaunchDarkly:
    """An environment binds flags to a LaunchDarkly project and environment. Its API is reached with the access token in
    the variable `credentials` names."""

    project: str
    environment: str
    credentials: tuple[str, ...] = ("LAUNCHDARKLY_ACCESS_TOKEN",)


@dataclass(frozen=True)
class SetFlag:
    """A journey step: the flag takes this value for one cast member, until the play ends."""

    flag: Flag
    value: str
    for_: Actor

    def __str__(self) -> str:
        return f"set {self.flag.key} to {self.value} for {self.for_.handle}"


@dataclass(frozen=True)
class Answers:
    """A journey step: the HTTP service answers this method and path with this status and body."""

    service: HttpService
    method: str
    path: str
    status: int = 200
    body: Any = None

    def __str__(self) -> str:
        return f"{self.service.name} answers {self.method} {self.path} with {self.status}"


@dataclass(frozen=True)
class PageAnswers:
    """A journey step: the page's request `request` (a `request(method, path)` from `ostler.book.wanted`) comes back with
    this status and body, whatever the server says. A body of "[]" is a list that came back empty."""

    request: Any
    status: int = 200
    body: Any = None

    @property
    def key(self) -> tuple[str, str]:
        return (str(getattr(self.request, "method", "")).upper(), str(getattr(self.request, "path", "")))

    def __str__(self) -> str:
        return f"the page's {getattr(self.request, 'text', 'request')} comes back with {self.status}"


@dataclass(frozen=True)
class Answered:
    """What the model holds a service answers for one method and path."""

    status: int = 200
    body: Any = None


@dataclass
class Told:
    """What a play told the model of its dependencies: the value of each flag a new user reads, the value each person was
    given, and what each HTTP service answers a method and path."""

    defaults: dict[str, str] = field(default_factory=dict)
    values: dict[tuple[str, str], str] = field(default_factory=dict)
    answered: dict[tuple[str, str, str], Answered] = field(default_factory=dict)
    page_answered: dict[tuple[str, str], Answered] = field(default_factory=dict)

    def flag(self, flag: Flag, by: Actor | None) -> str:
        """The value of a flag for the person calling: the value a step gave them, else the value a new user reads."""
        handle = (by if by is not None else SOLE).handle
        return self.values.get((flag.key, handle), self.defaults.get(flag.key, flag.default))

    def seed(self, flag: Flag, value: str) -> None:
        """The value a user never given one reads, as the flag service says at the start of a journey."""
        self.defaults[flag.key] = value

    def give(self, flag: Flag, handle: str, value: str) -> None:
        self.values[(flag.key, handle)] = value

    def answer(self, service: HttpService, method: str, path: str) -> Answered:
        """What a service answers a method and path: what a step told it, else a 200 with no body."""
        return self.answered.get((service.name, method, path), Answered())

    def page_answer(self, request: Any) -> Answered | None:
        """What the page was told its request to a method and path comes back with, or None when nothing was."""
        return self.page_answered.get((str(getattr(request, "method", "")).upper(), str(getattr(request, "path", ""))))

    def copy(self) -> Told:
        return Told(dict(self.defaults), dict(self.values), dict(self.answered), dict(self.page_answered))
