"""What the python book flow's commands and turns say."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict


class PythonBookReply(BaseModel):
    """What the owner's turn says it did, or what stopped it."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    done: str = ""
    blocked: str = ""


class Hole(BaseModel):
    """One thing the app does that the book does not state or does not play."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    kind: Literal["absent", "unproven", "shortcut"]
    what: str
    source: str
    element: str = ""

    @property
    def file(self) -> str:
        return self.source.split(":", 1)[0].strip()

    def __str__(self) -> str:
        return f"{self.kind}: {f'{self.element}: ' if self.element else ''}{self.what} ({self.source})"


class Findings(BaseModel):
    """What one reader wrote after comparing the app's code with its book."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    holes: tuple[Hole, ...]

    def standing_on(self, *roots: Path) -> tuple[Hole, ...]:
        """The holes whose file is in the app."""
        return tuple(hole for hole in self.holes if hole.file and any((root / hole.file).is_file() for root in roots))


class PythonBookOutcome(BaseModel):
    """The book the run committed, how many laps it took, each step of a manual the app does not do, and each hole the last reader found, which the owner worked on after and no reader compared again."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str
    laps: int
    unmarked: str = ""
    app_bugs: tuple[str, ...] = ()
    holes: tuple[str, ...] = ()
