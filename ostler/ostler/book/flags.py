"""The flag service a book plays against: the role, the stand-in's variant that talks to its admin API, and the choice
an environment makes."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from ostler.book.dependencies import AppFlags, Flag, FlagGiven, LaunchDarkly, StandIn
from ostler.book.environment import Environment
from ostler.book.errors import BookError
from ostler.book.outcome import Done


class UnknownFlag(BookError):
    """The flag service holds no flag of this key."""

    def __init__(self, key: str) -> None:
        super().__init__(f"no flag {key}")
        self.key = key


class NotFound(BookError):
    """A vendor's API holds nothing at the path asked."""


@dataclass(frozen=True)
class FlagRead:
    """One evaluation the app made: the flag, the user, the part of the app that read it and the value it got."""

    flag_key: str
    user: str
    part: str
    value: str


class FlagService(Protocol):
    """Reads and gives a user's flag value. `give` returns the undo that puts the user's value back. A service whose reads
    the play cannot see has `observed` false."""

    observed: bool

    def value(self, flag: Flag, user: str) -> str | None: ...

    def new_user(self, flag: Flag) -> str: ...

    def give(self, flag: Flag, user: str, value: str) -> Callable[[], str | None]: ...

    def clear(self, flag: Flag, user: str) -> str | None: ...

    def mark(self) -> int: ...

    def reads(self, since: int) -> list[FlagRead]: ...


class StandInFlags:
    """The flag stand-in ostler runs, reached through its admin API."""

    observed = True

    def __init__(self, address: str, timeout: float = 10.0) -> None:
        self.address = address.rstrip("/")
        self.timeout = timeout

    def call(self, method: str, path: str, body: Any = None, flag: str = "") -> Any:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.address + path, data=data, method=method,
                                         headers={"Content-Type": "application/json"} if data is not None else {})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as reply:
                raw = reply.read()
        except urllib.error.HTTPError as refused:
            if refused.code == 404 and flag:
                raise UnknownFlag(flag) from None
            raise BookError(f"the flag stand-in answered {refused.code} to {method} {path}") from None
        except urllib.error.URLError as down:
            raise BookError(f"the flag stand-in at {self.address} cannot be reached: {down.reason}") from None
        return json.loads(raw) if raw else None

    @staticmethod
    def user_path(flag: Flag, user: str) -> str:
        return f"/admin/flags/{urllib.parse.quote(flag.key, safe='')}/users/{urllib.parse.quote(user, safe='')}"

    def value(self, flag: Flag, user: str) -> str | None:
        return self.call("GET", self.user_path(flag, user), flag=flag.key)["value"]

    def new_user(self, flag: Flag) -> str:
        return self.call("GET", self.user_path(flag, "new-user-probe"), flag=flag.key)["new_user"]

    def give(self, flag: Flag, user: str, value: str) -> Callable[[], str | None]:
        before = self.call("PUT", self.user_path(flag, user), {"value": value}, flag=flag.key)["before"]

        def undo() -> str | None:
            if before is None:
                return self.clear(flag, user)
            self.call("PUT", self.user_path(flag, user), {"value": before}, flag=flag.key)
            return before

        return undo

    def clear(self, flag: Flag, user: str) -> str | None:
        """Drops the value given to the user, who then reads what a new user reads."""
        self.call("DELETE", self.user_path(flag, user), flag=flag.key)
        return self.new_user(flag)

    def mark(self) -> int:
        return int(self.call("GET", "/admin/mark")["seq"])

    def reads(self, since: int) -> list[FlagRead]:
        return [FlagRead(r["flag"], r["user"], r["part"], r["value"]) for r in self.call("GET", f"/admin/reads?since={since}")]


class LaunchDarklyFlags:
    """The LaunchDarkly variant, through its REST API. A play gives a person a value as an individual user target on the
    flag in the bound environment, and takes it back by removing that target. A new user reads the fallthrough
    variation, or the off variation while the flag is off. The SDK's evaluations stay in LaunchDarkly, so the reads are
    not observed."""

    observed = False
    api = "https://app.launchdarkly.com/api/v2"
    semantic = "application/json; domain-model=launchdarkly.semanticpatch"

    def __init__(self, binding: LaunchDarkly, send: Callable[[str, str, Any, str], Any] | None = None, timeout: float = 10.0) -> None:
        self.binding = binding
        self.timeout = timeout
        self.send = send or self.http

    def http(self, method: str, path: str, body: Any, kind: str) -> Any:
        token = os.environ.get(self.binding.credentials[0], "")
        if not token:
            raise BookError(f"LaunchDarkly needs an API access token in {self.binding.credentials[0]}: "
                            "copy one with writer access from Account settings, Authorization")
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": token, **({"Content-Type": kind} if data is not None else {})}
        request = urllib.request.Request(self.api + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as reply:
                raw = reply.read()
        except urllib.error.HTTPError as refused:
            if refused.code == 404:
                raise NotFound(f"LaunchDarkly holds nothing at {path}") from None
            raise BookError(f"LaunchDarkly answered {refused.code} to {method} {path}: "
                            f"{refused.read().decode(errors='replace')[:300]}") from None
        except urllib.error.URLError as down:
            raise BookError(f"LaunchDarkly cannot be reached: {down.reason}") from None
        return json.loads(raw) if raw else None

    def path(self, flag: Flag) -> str:
        return f"/flags/{urllib.parse.quote(self.binding.project, safe='')}/{urllib.parse.quote(flag.key, safe='')}"

    def read(self, flag: Flag) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        try:
            got = self.send("GET", f"{self.path(flag)}?env={urllib.parse.quote(self.binding.environment, safe='')}", None, "")
        except NotFound:
            raise UnknownFlag(flag.key) from None
        environment = got.get("environments", {}).get(self.binding.environment)
        if environment is None:
            raise BookError(f"LaunchDarkly flag {flag.key} has no environment {self.binding.environment} "
                            f"in project {self.binding.project}")
        return got["variations"], environment

    @staticmethod
    def label(variation: dict[str, Any], flag: Flag) -> str:
        name = variation.get("name")
        return name if name in flag.values else str(variation.get("value"))

    def index(self, variations: list[dict[str, Any]], flag: Flag, value: str) -> int:
        for at, variation in enumerate(variations):
            if self.label(variation, flag) == value:
                return at
        raise BookError(f"LaunchDarkly flag {flag.key} has no variation {value}: it has "
                        + ", ".join(self.label(v, flag) for v in variations))

    @staticmethod
    def targeted(environment: dict[str, Any], user: str) -> int | None:
        for target in [*environment.get("targets", []), *environment.get("contextTargets", [])]:
            if target.get("contextKind", "user") == "user" and user in target.get("values", []):
                return int(target["variation"])
        return None

    def value(self, flag: Flag, user: str) -> str | None:
        variations, environment = self.read(flag)
        at = self.targeted(environment, user)
        return None if at is None else self.label(variations[at], flag)

    def new_user(self, flag: Flag) -> str:
        variations, environment = self.read(flag)
        if not environment.get("on", False):
            at = environment.get("offVariation")
        else:
            at = environment.get("fallthrough", {}).get("variation")
        if at is None:
            raise BookError(f"LaunchDarkly flag {flag.key} serves a new user a percentage rollout in "
                            f"{self.binding.environment}, so no one value is what a new user reads")
        return self.label(variations[int(at)], flag)

    def target(self, flag: Flag, kind: str, user: str, variation: dict[str, Any]) -> None:
        self.send("PATCH", self.path(flag), {"environmentKey": self.binding.environment, "instructions": [
            {"kind": kind, "contextKind": "user", "variationId": variation["_id"], "values": [user]}]}, self.semantic)

    def give(self, flag: Flag, user: str, value: str) -> Callable[[], str | None]:
        variations, environment = self.read(flag)
        wanted = variations[self.index(variations, flag, value)]
        held = self.targeted(environment, user)
        before = None if held is None else self.label(variations[held], flag)
        if held is not None:
            self.target(flag, "removeTargets", user, variations[held])
        self.target(flag, "addTargets", user, wanted)

        def undo() -> str | None:
            if before is None:
                return self.clear(flag, user)
            self.give(flag, user, before)
            return before

        return undo

    def clear(self, flag: Flag, user: str) -> str | None:
        """Removes the user's individual target, so they read what a new user reads."""
        variations, environment = self.read(flag)
        held = self.targeted(environment, user)
        if held is not None:
            self.target(flag, "removeTargets", user, variations[held])
        return self.new_user(flag)

    def mark(self) -> int:
        return 0

    def reads(self, since: int) -> list[FlagRead]:
        return []


class ArrangedFlags:
    """The app's own flag service, set by the book's arrangement through the surface the journey plays on."""

    observed = False

    def __init__(self, sets: type[Any]) -> None:
        self.sets = sets
        self.surface: Any = None
        self.given: dict[tuple[str, str], str] = {}

    def value(self, flag: Flag, user: str) -> str | None:
        return self.given.get((flag.key, user))

    def new_user(self, flag: Flag) -> str:
        return flag.default

    def give(self, flag: Flag, user: str, value: str) -> Callable[[], str | None]:
        before = self.given.get((flag.key, user), flag.default)
        self.arrange(flag, user, value)
        return lambda: self.arrange(flag, user, before)

    def clear(self, flag: Flag, user: str) -> str | None:
        return self.given.pop((flag.key, user), None)

    def mark(self) -> int:
        return 0

    def reads(self, since: int) -> list[FlagRead]:
        return []

    def arrange(self, flag: Flag, user: str, value: str) -> str:
        outcome = self.surface.perform(self.sets(FlagGiven(flag, user, value)))
        if not isinstance(outcome, Done):
            raise BookError(f"{self.sets.__name__} did not set {flag.key} to {value} for {user}: {outcome}")
        self.given[(flag.key, user)] = value
        return value


def flag_service(environment: Environment) -> FlagService | None:
    """The flag service the environment binds, or None when it binds none a play can set."""
    if isinstance(environment.flags, StandIn):
        return StandInFlags(environment.address("flags"))
    if isinstance(environment.flags, LaunchDarkly):
        return LaunchDarklyFlags(environment.flags)
    if isinstance(environment.flags, AppFlags) and environment.flags.sets is not None:
        return ArrangedFlags(environment.flags.sets)
    return None
