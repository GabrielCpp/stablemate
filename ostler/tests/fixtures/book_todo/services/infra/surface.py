"""The platform as a surface: it reads what the stand-in platform holds and where its front door hands a path."""

from __future__ import annotations

from typing import Any

from ostler.book import Held, PlatformSurface, Router


class Platform(PlatformSurface):
    def handed(self, router: type[Router], path: str) -> str:
        return self.headers("platform", f"/route{path}").get("x-handed-to", "")

    def held(self, kind: str) -> dict[str, Held]:
        found: dict[str, Any] = self.read("platform", f"/held/{kind}")
        return {name: Held(frozenset(tuple(g) for g in body["grants"]), body["runs_as"], frozenset(body["reaches"]),
                           frozenset(tuple(a) for a in body["asks"])) for name, body in found.items()}
