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


class Behaviour(BaseModel):
    """One thing the app does, as its code shows it."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    id: str = Field(min_length=1)
    what: str = Field(min_length=1)
    source: str = Field(min_length=1)


class Listed(BaseModel):
    """What one reader of the code alone listed for one area of the app, and the files it read whole."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    files: tuple[str, ...] = Field(min_length=1)
    behaviours: tuple[Behaviour, ...]


class Hole(BaseModel):
    """One behaviour of the app that the book leaves out, states wrongly, or leaves unsettled."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    kind: Literal["absent", "wrong", "unsettled"]
    what: str
    source: str
    element: str = ""
    behaviour: str = Field(default="", description="the id in the list, empty when the list has none")

    @property
    def file(self) -> str:
        return self.source.split(":", 1)[0].strip()

    def __str__(self) -> str:
        return f"{self.kind}: {f'{self.element}: ' if self.element else ''}{self.what} ({self.source})"


class Findings(BaseModel):
    """What one reader wrote after comparing the code of one area with its book: where each listed behaviour is settled, and each hole."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    settled: dict[str, str] = Field(description="the id of each behaviour with no hole, and the file of the book that says it or `left out: why`")
    holes: tuple[Hole, ...]

    def standing_on(self, app: Path) -> tuple[Hole, ...]:
        """The holes whose file is in the app."""
        return tuple(hole for hole in self.holes if hole.file and (app / hole.file).is_file())


class AreaRead(BaseModel):
    """How one area was read: the behaviours listed, how many the first reader found exact, the readers it took, and what the book leaves out with a reason."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    area: str
    listed: int
    exact_at_first: int
    readers: int
    left_out: tuple[str, ...] = ()


class BookKept(BaseModel):
    """One book the run judged finished: the turns it took, why it was not played, and how each area of it was read."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str
    turns: int = 0
    unplayed: str = ""
    areas: tuple[AreaRead, ...] = ()


class BooksKept(BaseModel):
    """Every book of the run, in the order it was judged."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    books: tuple[BookKept, ...] = ()
