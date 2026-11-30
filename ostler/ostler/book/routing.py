"""How a request a page sends reaches the host that answers it: a `Router` hands paths to hosts, each `Route` naming the
paths it takes, the host they go to and the prefix the owner's book does not state."""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True)
class Route:
    """`path` is `/api/**` for `/api` and anything under it, and a path with no `**` for that path alone. `to` is the host
    name the path is handed to. `drops` is a prefix present at the router and absent from the path the owner's book states."""

    path: str
    to: str
    drops: str = ""

    def matches(self, path: str) -> bool:
        if not self.path.endswith("**"):
            return path == self.path
        base = self.path.removesuffix("**").rstrip("/")
        return path == base or path.startswith(base + "/")

    def dropped(self, path: str) -> str:
        """The path as the owner's book states it: `drops` taken off its front, on a segment boundary."""
        prefix = self.drops.rstrip("/")
        if not prefix or not (path == prefix or path.startswith(prefix + "/")):
            return path
        return path[len(prefix):] or "/"

    def sample(self) -> str:
        """A path this route takes: its pattern with `**` replaced by `ostler-probe`, and a leading `/` where the pattern has none."""
        path = self.path.replace("**", "ostler-probe")
        return path if path.startswith("/") else "/" + path

    def line(self) -> str:
        return f"{self.path} -> {self.to}" + (f" (drops {self.drops})" if self.drops else "")


class Router:
    """Subclass per router. `host` names the host that receives the request first, `routes` hand its paths on, in order,
    and the docstring says what it does."""

    host: ClassVar[str] = ""
    routes: ClassVar[tuple[Route, ...]] = ()
    source: ClassVar[tuple[str, ...]] = ()

    @classmethod
    def describe(cls) -> str:
        return "\n".join([inspect.cleandoc(cls.__doc__ or ""), *(route.line() for route in cls.routes)]).strip()

    @classmethod
    def route_of(cls, path: str) -> Route | None:
        """The first route, in order, that takes the path."""
        return next((route for route in cls.routes if route.matches(path)), None)
