"""What a service runs on: a `Runtime` says where a service runs, a `Resource` says what the platform holds for the product,
and a `Grant` says who may use either. A platform book states them and a run compares each with what the live platform answers."""

from __future__ import annotations

import inspect
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, ClassVar, Mapping

from ostler.book.environment import Environment
from ostler.book.errors import BookError
from ostler.book.wanted import Wanted

RUNTIME = "runtime"
READ_TIMEOUT = 30


@dataclass(frozen=True)
class Grant:
    """`who` is an account the book declares as a `Resource`, or the platform's own word such as `allUsers`, and a word in braces
    is filled from the environment's `names`. `may` is the platform's role word. `within` is the part of the thing the grant
    covers, such as a path prefix of a bucket, and empty for the whole of it."""

    who: type[Resource] | str
    may: str
    within: str = ""

    def text(self, who: str = "") -> str:
        return f"{who or (self.who if isinstance(self.who, str) else self.who.__name__)} {self.may}" + (f" within {self.within}" if self.within else "")


class Resource:
    """Subclass per thing the platform holds for the product. `kind` is a word for what it is, such as `bucket`, `account`,
    `secret`, `schedule` or `database`. `name` is the platform's name for it, and a word in braces is filled from the
    environment's `names`. `grants` say who may use it. A thing that sends a request on its own, as a schedule does, states it
    in `sends` and the host it goes to in `to`. `source` points at the code that creates it. The docstring says what it is for."""

    kind: ClassVar[str] = ""
    name: ClassVar[str] = ""
    grants: ClassVar[tuple[Grant, ...]] = ()
    sends: ClassVar[tuple[Wanted, ...]] = ()
    to: ClassVar[str] = ""
    source: ClassVar[tuple[str, ...]] = ()

    @classmethod
    def describe(cls) -> str:
        lines = [inspect.cleandoc(cls.__doc__ or ""), f"kind: {cls.kind}", f"name: {cls.name}", *(f"grant: {g.text()}" for g in cls.grants),
                 *(f"sends: {getattr(s, 'text', '')}" for s in cls.sends)]
        return "\n".join([*lines, *([f"to: {cls.to}"] if cls.to else [])]).strip()


class Runtime:
    """Subclass per unit that runs one service. `host` is the service name, the word an endpoint's host or a route's `to` uses.
    `name` is the platform's name for the unit, and a word in braces is filled from the environment's `names`. `runs_as` is the
    account it runs as, `grants` say who may call it and `reaches` are the resources its configuration names. `source` points at
    the code that deploys it. The docstring says what it runs."""

    host: ClassVar[str] = ""
    name: ClassVar[str] = ""
    runs_as: ClassVar[type[Resource] | None] = None
    grants: ClassVar[tuple[Grant, ...]] = ()
    reaches: ClassVar[tuple[type[Resource], ...]] = ()
    source: ClassVar[tuple[str, ...]] = ()

    @classmethod
    def describe(cls) -> str:
        lines = [inspect.cleandoc(cls.__doc__ or ""), f"host: {cls.host}", f"name: {cls.name}",
                 *([f"runs as: {cls.runs_as.__name__}"] if cls.runs_as is not None else []), *(f"grant: {g.text()}" for g in cls.grants),
                 *([f"reaches: {', '.join(r.__name__ for r in cls.reaches)}"] if cls.reaches else [])]
        return "\n".join(lines).strip()


@dataclass(frozen=True)
class Held:
    """What the live platform answers for one runtime or resource: `grants` as `(who, may, within)` and every name as the platform
    spells it, `runs_as` the account, `reaches` the names of the resources its configuration names and `asks` the `(verb, path)` of
    each request it sends."""

    grants: frozenset[tuple[str, str, str]] = frozenset()
    runs_as: str = ""
    reaches: frozenset[str] = frozenset()
    asks: frozenset[tuple[str, str]] = frozenset()


def filled(text: str, environment: Environment) -> str:
    """The text with each word in braces taken from the environment's `names`."""
    try:
        return text.format(**environment.names)
    except (KeyError, IndexError, ValueError) as unknown:
        raise BookError(f"{text!r} names {unknown}, which environment {environment.name!r} does not state in `names`") from None


def platform_name(element: type[Resource] | type[Runtime], environment: Environment) -> str:
    return filled(element.name, environment)


def who_of(grant: Grant, environment: Environment) -> str:
    return platform_name(grant.who, environment) if isinstance(grant.who, type) else filled(grant.who, environment)


def stated_grants(element: type[Resource] | type[Runtime], environment: Environment) -> frozenset[tuple[str, str, str]]:
    return frozenset((who_of(g, environment), g.may, g.within) for g in element.grants)


def response_headers(address: str, path: str) -> Mapping[str, str]:
    """The headers of the answer to a GET of `path` at `address`, whatever its status, with every name in lower case."""
    try:
        with urllib.request.urlopen(address.rstrip("/") + path, timeout=READ_TIMEOUT) as answer:
            return {key.lower(): value for key, value in answer.headers.items()}
    except urllib.error.HTTPError as refused:
        return {key.lower(): value for key, value in refused.headers.items()}
    except (urllib.error.URLError, OSError) as unreachable:
        raise BookError(f"GET {address}{path} could not be read: {unreachable}") from None


class PlatformSurface:
    """The base of the surface of a platform book. It performs no step and has no rows. A subclass offers `handed(router, path)`,
    the host the live front door hands `path` to, and `held(kind)`, everything of that kind the platform holds as a `Held` by
    platform name, with `"runtime"` for the runtimes. `read` and `headers` reach a host of the environment over HTTP."""

    name = "platform"

    def __init__(self, environment: Environment) -> None:
        self.environment = environment

    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None

    def reset(self) -> None:
        return None

    def perform(self, step: Any) -> Any:
        raise BookError("a platform book performs no step: it states what the platform holds and a run compares it")

    def rows(self) -> tuple[object, ...]:
        return ()

    def read(self, host: str, path: str, body: Any = None) -> Any:
        """The JSON the host answers to a GET of `path`, or to a POST of `body` as JSON when one is given."""
        url = self.environment.address(host).rstrip("/") + path
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data is not None else {})
        try:
            with urllib.request.urlopen(request, timeout=READ_TIMEOUT) as answer:
                return json.loads(answer.read() or "null")
        except urllib.error.HTTPError as refused:
            raise BookError(f"{host} answered {refused.code} to {request.get_method()} {path}") from None
        except (urllib.error.URLError, OSError) as unreachable:
            raise BookError(f"{host} could not be read at {path}: {unreachable}") from None

    def headers(self, host: str, path: str) -> Mapping[str, str]:
        """The headers of the host's answer to a GET of `path`, whatever its status, with every name in lower case."""
        return response_headers(self.environment.address(host), path)
