"""The words a fixture and a journey write their steps with."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Generator
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ostler.servicebook.words import Entry


class FixtureCall:
    def __init__(self, of: Any, sends: dict[str, Any]) -> None:
        self.of, self.sends = of, sends


type Steps = Generator[Any, Any, Any]


class Fixture:
    def __init__(self, record: Any, steps: Callable[..., Steps]) -> None:
        self.record, self.steps = record, steps
        self.__name__, self.__doc__, self.__module__ = str(getattr(steps, "__name__", "")), steps.__doc__, steps.__module__

    def __call__(self, *given: Any, **sends: Any) -> Any:
        return FixtureCall(self, dict(inspect.signature(self.steps).bind_partial(*given, **sends).arguments))


def fixture(record: Any) -> Callable[[Callable[..., Steps]], Fixture]:
    return lambda steps: Fixture(record, steps)


class Until:
    def __init__(self, request: Any, shows: Callable[[Any], Any], within: str) -> None:
        self.request, self.shows, self.within = request, shows, within


def until(request: Any, shows: Callable[[Any], Any], *, within: str) -> Any:
    return Until(request, shows, within)


class Restart:
    """A step on an entry of the journey's own book, by its name, or on one another book declares."""

    def __init__(self, entry: str | Entry) -> None:
        self.entry = entry


def restart(entry: str | Entry) -> Any:
    return Restart(entry)


class Clear(Restart):
    """Quits the app behind an entry and forgets everything it saved."""


def clear(entry: str | Entry) -> Any:
    return Clear(entry)


class Stop(Restart):
    """Cuts the app behind an entry off, until `start` or the end of the journey."""


def stop(entry: str | Entry) -> Any:
    return Stop(entry)


class Start(Restart):
    """Lets the app behind a stopped entry answer again."""


def start(entry: str | Entry) -> Any:
    return Start(entry)


class Offline(Restart):
    """Takes the network from every person's browser or from the phone, until `online` or the end of the journey."""


def offline(entry: str) -> Any:
    return Offline(entry)


class Online(Restart):
    """Gives the browsers or the phone their network back."""


def online(entry: str) -> Any:
    return Online(entry)


class Away(Restart):
    """Leaves the app open and goes to another one, until `returned`."""


def away(entry: str) -> Any:
    return Away(entry)


class Returned(Restart):
    """Comes back to the app a step went away from, as it was left."""


def returned(entry: str) -> Any:
    return Returned(entry)


class Lock(Restart):
    """Takes the secret store from a desktop app, until `unlock` or the end of the journey."""


def lock(entry: str) -> Any:
    return Lock(entry)


class Unlock(Restart):
    """Gives a desktop app its secret store back."""


def unlock(entry: str) -> Any:
    return Unlock(entry)


class Hold:
    """Keeps a call of a page from being answered, until `release` or the end of the journey."""

    def __init__(self, call: Any) -> None:
        self.call = call


hold: Any = Hold


class Release(Hold):
    """Lets a held call through, and gives its answer."""


release: Any = Release


class Counted:
    """Holds how often an endpoint was called since the last count of it, or since the journey began, and what each call carried."""

    def __init__(self, of: Any, times: int, carried: Any, query: dict[str, str] | None, path: dict[str, Any]) -> None:
        if not isinstance(times, int) or isinstance(times, bool) or times < 0:
            raise ValueError(f"asked() takes times as a whole number, 0 or more, and got {times!r}")
        if (carried is not None or query is not None) and not times:
            raise ValueError("asked() with times=0 states no call, and carried and query say what a call carried")
        self.operation, self.times, self.carried, self.query, self.path = of, times, carried, query or {}, path


def asked(of: Any, *, times: int = 1, carried: Any = None, query: dict[str, str] | None = None, **path: Any) -> Any:
    return Counted(of, times, carried, query, path)


class Kept:
    """Reads the records a person's browser keeps for a state."""

    def __init__(self, state: Any, actor: Any, least: int) -> None:
        if not isinstance(least, int) or isinstance(least, bool) or least < 0:
            raise ValueError(f"kept() takes least as a whole number, 0 or more, and got {least!r}")
        self.state, self.actor, self.least = state, actor, least


def kept(state: Any, actor: Any, *, least: int = 1) -> Any:
    return Kept(state, actor, least)


class TypedLine:
    def __init__(self, line: str, actor: Any) -> None:
        self.line, self.actor = line, actor


def typed(line: str, actor: Any) -> Any:
    """Types one line in a terminal, right or wrong, and gives the exit code and what was printed."""
    return TypedLine(line, actor)


class SignedInAgain:
    def __init__(self, actor: Any) -> None:
        self.actor = actor


def signed_in_again(actor: Any) -> Any:
    """Asks for a new proof for the same person. The old one stays as it was."""
    return SignedInAgain(actor)


class Turned:
    def __init__(self, flag: Any, actor: Any, on: bool) -> None:
        self.flag, self.actor, self.on = flag, actor, on


def turned(flag: Any, actor: Any, *, on: bool = True) -> Any:
    """Turns a flag on or off for one person, until the journey ends."""
    return Turned(flag, actor, on)


class Step:
    def __init__(self, text: str, missing: str, due: str) -> None:
        self.text, self.missing, self.due = " ".join(text.split()), missing, due


def step(text: str, *, missing: str = "", due: str = "") -> Any:
    """Opens one step of a use case, in the words of the manual. `missing` says why the app has no way to do it, and
    `due` names the folder of the milestone that will deliver it, such as `products/acme/milestones/0002-lists`."""
    if missing and due:
        raise ValueError("a step is missing from the app or due with a milestone, and never both")
    return Step(text, missing, due)


class NotInApp(Exception):
    """The app has no way to do a step of its manual, and the message says what is not there."""


class Due(Exception):
    """A step of the manual that a milestone still has to deliver, and the message names the milestone."""


class Later:
    def __init__(self, time: str) -> None:
        if not time.strip():
            raise ValueError("later() needs a non-empty duration such as '72 hours'")
        self.time = time


later = Later


class SeedCall:
    def __init__(self, job: str, **params: Any) -> None:
        if not job.strip():
            raise ValueError("seed() needs a non-empty job name")
        self.job, self.params = job, dict(params)


seed = SeedCall
