"""What a command prints, as the shapes an exit may declare."""

from __future__ import annotations

from dataclasses import dataclass

from ostler.book.http import Answer, Field, List, Object, Shape, Str
from ostler.book.status import Exited

STDERR = Object("Stderr", message=Field(Str()))
"""The body of an exit that is read from stderr: the message the program gave."""


def Exit(code: int, shape: Shape | None, means: str, *, why: str = "") -> Answer:
    """One exit the command may give. A zero exit is a success and any other a
    refusal. `shape` describes stdout: an `Object` or `List` for JSON, `Lines`
    for text, `Columns` for one record per line, `STDERR` to read the message
    from stderr, None for no output."""
    return Answer(Exited(code), shape, means, why=why)


@dataclass(frozen=True)
class Lines(List):
    """Text printed one line per item. A line that starts with one of `opaque`
    is one the model cannot predict and is left out of the comparison."""

    of: Shape = Str()
    opaque: tuple[str, ...] = ()

    def read(self, text: str) -> list[str]:
        return [line for line in text.splitlines() if not line.startswith(self.opaque)]

    def describe(self) -> str:
        shown = "lines of text"
        return f"{shown} (not compared: lines starting {', '.join(repr(p) for p in self.opaque)})" if self.opaque else shown


@dataclass(frozen=True)
class Columns(List):
    """One record per line, its fields in the order `of` declares them with
    spaces between. The last field takes the rest of the line. The records are
    compared as a JSON list of them is, so a record whose id the play never
    learned is left out."""

    of: Object = Object()

    def read(self, text: str) -> list[dict[str, str]]:
        names = list(self.of.fields)
        return [dict(zip(names, line.split(None, len(names) - 1))) for line in text.splitlines()]

    def describe(self) -> str:
        return "one line per record: " + " ".join("{" + name + "}" for name in self.of.fields)
