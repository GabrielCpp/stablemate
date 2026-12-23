"""What the python book flow's commands and turns say."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from workhorse.pyflow import dry_run


class PythonBookReply(BaseModel):
    """What the owner's turn says it did, or what stopped it."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    done: str = ""
    blocked: str = ""


class Hole(BaseModel):
    """One thing the app does that the book does not state or does not play."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    kind: Literal["absent", "unproven", "shortcut"] = Field(
        description="`absent`: no element, case or part states it. `unproven`: the book states it and no play shows it, though one could. `shortcut`: a fixture or a scenario makes its data by a way no user or service of the app has."
    )
    what: str = Field(description="What a user or a caller does and what they get, in one sentence.")
    source: str = Field(description="The app's file that does it, from the app's root, as `path::symbol`.")
    element: str = Field(default="", description="The book's element it belongs to. Empty when the book has none.")

    @property
    def file(self) -> str:
        return self.source.split(":", 1)[0].strip()

    def __str__(self) -> str:
        return f"{self.kind}: {f'{self.element}: ' if self.element else ''}{self.what} ({self.source})"


@dry_run(holes=[])
class AuditReply(BaseModel):
    """Every hole a fresh reader found between the app's code and its book."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    holes: tuple[Hole, ...] = Field(description="Every hole, one entry each. Empty only when the book states and plays everything the code does.")

    def standing_on(self, *roots: Path) -> AuditReply:
        """The holes whose file is in the app."""
        return AuditReply(holes=tuple(hole for hole in self.holes if hole.file and any((root / hole.file).is_file() for root in roots)))


class PythonBookOutcome(BaseModel):
    """The book the run committed, how many laps it took since its last audit, each step of a manual the app does not do, and each hole the last audit still found."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str
    laps: int
    unmarked: str = ""
    app_bugs: tuple[str, ...] = ()
    holes: tuple[str, ...] = ()
