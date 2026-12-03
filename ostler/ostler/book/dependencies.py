"""What a book says an app depends on: the flags, event streams and HTTP services it names, how an environment binds
each one, the requests an action makes of a service, and the journey steps that set a dependency."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ostler.book.cast import SOLE, Actor


@dataclass(frozen=True)
class Flag:
    """A feature flag. `values` are the values it can take, the last being what a user the flag service has never heard of reads.
    `settings` maps each part of the app that reads it to the app setting that holds the flag service's address."""

    key: str
    values: tuple[str, ...]
    settings: dict[str, str] = field(default_factory=dict)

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
    """A third-party HTTP service the app calls: the setting per part that holds its address."""

    name: str
    settings: dict[str, str] = field(default_factory=dict)

    def __hash__(self) -> int:
        return hash(("service", self.name))

    def __str__(self) -> str:
        return self.name


Dependency = Flag | EventStream | HttpService


@dataclass(frozen=True)
class Request:
    """One request an action makes of an HTTP service: its method and path, and the body fields the book names."""

    service: HttpService
    method: str
    path: str
    fields: dict[str, Any] = field(default_factory=dict)

    def __hash__(self) -> int:
        return hash((self.service, self.method, self.path))


@dataclass(frozen=True)
class StandIn:
    """An environment binds a dependency to the local stand-in ostler runs."""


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

    def copy(self) -> Told:
        return Told(dict(self.defaults), dict(self.values), dict(self.answered))
