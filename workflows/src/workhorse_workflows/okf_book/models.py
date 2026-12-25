"""What the owner of a book answers, what a reader of it writes, and what a run ends with."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from workhorse.pyflow import dry_run


@dry_run(status="done", said="dry run")
class OwnerReply(BaseModel):
    """How the owner's turn ended."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    status: Literal["done", "blocked"] = Field(description="done when the book is finished, blocked when only a person can remove what stops you")
    said: str = Field(description="what you changed in the book, or what stops you and what you need from the person")
    unplayable: str = Field(default="", description="why no stack on this machine can run the app, and empty when one can")


class Hole(BaseModel):
    """One behaviour of the app that the book leaves out, states wrongly, or leaves unsettled."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    kind: Literal["absent", "wrong", "unsettled"]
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

    def standing_on(self, app: Path) -> tuple[Hole, ...]:
        """The holes whose file is in the app."""
        return tuple(hole for hole in self.holes if hole.file and (app / hole.file).is_file())


class BookKept(BaseModel):
    """One book the run judged finished: whether it changed, the turns it took, why it was not played, and the holes its last reader found."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str
    turns: int = 0
    unplayed: str = ""
    holes: tuple[str, ...] = ()


class BooksKept(BaseModel):
    """Every book of the run, in the order it was judged."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    books: tuple[BookKept, ...] = ()
