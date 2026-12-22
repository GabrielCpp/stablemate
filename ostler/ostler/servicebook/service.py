"""The service a book is about, and the entries it is reached by."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Literal

type Kind = Literal["http", "grpc", "page", "mobile", "desktop", "command", "event", "clock", "files"]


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
