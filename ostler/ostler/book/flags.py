"""The flag service a book plays against: the role, the stand-in's variant that talks to its admin API, and the choice
an environment makes."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from ostler.book.dependencies import Flag, LaunchDarkly, StandIn
from ostler.book.environment import Environment
from ostler.book.errors import BookError


class UnknownFlag(BookError):
    """The flag service holds no flag of this key."""

    def __init__(self, key: str) -> None:
        super().__init__(f"no flag {key}")
        self.key = key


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
    """The LaunchDarkly variant. It comes in a later slice."""

    observed = False

    def __init__(self, binding: LaunchDarkly) -> None:
        self.binding = binding

    def value(self, flag: Flag, user: str) -> str | None:
        raise NotImplementedError("LaunchDarkly comes in slice 4")

    def new_user(self, flag: Flag) -> str:
        raise NotImplementedError("LaunchDarkly comes in slice 4")

    def give(self, flag: Flag, user: str, value: str) -> Callable[[], str | None]:
        raise NotImplementedError("LaunchDarkly comes in slice 4")

    def clear(self, flag: Flag, user: str) -> str | None:
        raise NotImplementedError("LaunchDarkly comes in slice 4")

    def mark(self) -> int:
        raise NotImplementedError("LaunchDarkly comes in slice 4")

    def reads(self, since: int) -> list[FlagRead]:
        raise NotImplementedError("LaunchDarkly comes in slice 4")


def flag_service(environment: Environment) -> FlagService | None:
    """The flag service the environment binds, or None when it binds none."""
    if isinstance(environment.flags, StandIn):
        return StandInFlags(environment.address("flags"))
    if isinstance(environment.flags, LaunchDarkly):
        return LaunchDarklyFlags(environment.flags)
    return None
