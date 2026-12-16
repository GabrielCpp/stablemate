"""What a service hands ostler: how to make a fresh model, the one surface the
service exposes, its journeys, its stack, what it declares (endpoints, or
screens and the interactions on them, or the routers, runtimes and resources of a platform), the lifecycle matrices it answers for, and the words a command line
may use to name a request."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Generic, Mapping, TypeVar

from ostler.book.arrange import Arrange
from ostler.book.boundary import Person
from ostler.book.cast import SOLE, Actor
from ostler.book.dependencies import Dependency
from ostler.book.domain import App
from ostler.book.environment import OSTLER, Environment
from ostler.book.errors import BookError
from ostler.book.event import Event
from ostler.book.http import Endpoint
from ostler.book.inputs import Diverges
from ostler.book.journey import Journey
from ostler.book.model import Model
from ostler.book.outcome import Refusals
from ostler.book.platform import Resource, Runtime
from ostler.book.routing import Router
from ostler.book.screen import Interaction, Screen
from ostler.book.stack import Stack
from ostler.book.state import Axes
from ostler.book.surface import Surface
from ostler.book.features import Features
from ostler.book.witness import Unseen
from ostler.qa.addresses import LEASE_ENV

S = TypeVar("S", bound=Model)


@dataclass(frozen=True)
class Documentation:
    """The documentation a book of an outside system is written from: the web address prefixes
    every source pointer of the book lies under."""

    sites: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.sites:
            raise BookError("Documentation needs at least one site: give Documentation(sites=(\"https://vendor.example.com/docs\",))")
        for site in self.sites:
            if not site.startswith(("https://", "http://")) or site in ("https://", "http://"):
                raise BookError(f"Documentation site {site!r} is no http(s) address")


@dataclass
class Service(Generic[S]):
    name: str
    new_model: Callable[[date], S]
    surface: Callable[[Environment], Surface]
    journeys: tuple[type[Journey], ...] = ()
    stack: Callable[[str], Stack] = field(default=lambda log_dir: Stack((), log_dir))
    endpoints: tuple[type[Endpoint], ...] = ()
    screens: tuple[type[Screen], ...] = ()
    routers: tuple[type[Router], ...] = ()
    runtimes: tuple[type[Runtime], ...] = ()
    resources: tuple[type[Resource], ...] = ()
    interactions: tuple[type[Interaction[Any]], ...] = ()
    matrices: tuple[Axes[S], ...] = ()
    words: Mapping[str, object] = field(default_factory=dict)
    cast: tuple[Actor, ...] = (SOLE,)
    unseen: tuple[Unseen, ...] = ()
    health: tuple[type[Journey], ...] = ()
    watch: tuple[Endpoint, ...] = ()
    refusals: Refusals = Refusals()
    diverges: tuple[Diverges, ...] = ()
    outside: tuple[type[Arrange[Any]], ...] = ()
    events: tuple[type[Event], ...] = ()
    app: App | None = None
    documentation: Documentation | None = None
    records: tuple[type, ...] = ()
    environments: dict[str, Environment] = field(default_factory=dict)
    default_environment: str = ""
    languages: tuple[str, ...] = ()
    person: Person | None = None
    dependencies: tuple[Dependency, ...] = ()
    standalone: str = ""
    features: Features | None = None

    def __post_init__(self) -> None:
        for kind, gathered in (self.features.held if self.features is not None else {}).items():
            setattr(self, kind, tuple(dict.fromkeys((*getattr(self, kind), *gathered))))
        self.declared()

    def declared(self) -> None:
        if self.app is not None and self.documentation is not None:
            raise BookError(f"{self.name} declares both app and documentation: a book describes code in the repository or a system outside it, not both")
        if self.refusals.unknown_flag is not None:
            raise BookError(f"{self.name} declares unknown_flag for every endpoint: declare it on each Command, which prints its own usage")

    @property
    def language(self) -> str:
        """The first language the service declares, which a journey plays in unless it names another."""
        if not self.languages:
            raise BookError(f"{self.name} declares no languages: give Service languages=(...), the first being the one a journey plays in")
        return self.languages[0]

    def environment(self, name: str | None = None) -> Environment:
        """The environment *name* names. Unnamed, a process under a stack lease plays the one environment ostler serves, and any other plays the default."""
        chosen = name or self._leased_environment() or self.default_environment
        if chosen not in self.environments:
            raise BookError(f"{self.name} has no environment {chosen!r}; the environments are " + ", ".join(self.environments))
        return self.environments[chosen]

    def delivery(self, environment: Environment) -> Any:
        """The delivery the environment names, else on a local environment the bus the book's event stream names, on the
        stack's AWS emulator. Streams on two buses are refused there, because one run taps one bus."""
        from ostler.book.delivery import Bus
        from ostler.book.dependencies import EventStream

        if environment.delivery is not None or not environment.local:
            return environment.delivery
        buses = list(dict.fromkeys(d.name for d in self.dependencies if isinstance(d, EventStream)))
        if len(buses) > 1:
            raise BookError(f"{self.name} declares event streams on {' and '.join(buses)}, and a local run taps one bus: "
                            "name the one this environment carries with delivery=Bus(name)")
        return Bus(buses[0], endpoint=environment.address("aws")) if buses else None

    def _leased_environment(self) -> str:
        if not os.environ.get(LEASE_ENV, ""):
            return ""
        served = [key for key, environment in self.environments.items() if any(url.startswith(OSTLER) for url in environment.hosts.values())]
        return served[0] if len(served) == 1 else ""
