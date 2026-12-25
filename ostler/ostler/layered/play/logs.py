"""Holds the lines a running app printed against those the book says it prints."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from ostler import words
from ostler.layered import wiring
from ostler.layered.play.calling import Sent, printed
from ostler.layered.play.draws import ANYTHING, Draws, Unsaid
from ostler.layered.play.expecting import Expected
from ostler.layered.play.matching import Difference, brief
from ostler.layered.play.showing import BLANK
from ostler.layered.shared_part import printed as lines_of

STREAMS = ("out", "err")
TOLD = 5


@dataclass(frozen=True)
class Line:
    """A line the book says one step printed."""

    entry: str
    step: str
    stream: str
    text: str
    pattern: str


class Logs:
    """The lines each step asks for, kept until the app is stopped and its log is read."""

    def __init__(self, ns: dict[str, Any]) -> None:
        self.wanted: list[Line] = []
        self.known: dict[str, list[str]] = {stream: [] for stream in STREAMS}
        for element in (*wiring.sub_of(ns, words.Entry), *wiring.sub_of(ns, words.Around)):
            for shows in lines_of(element) if element.on is not words.command else ():
                for stream in STREAMS:
                    self.known[stream] += [BLANK.sub(ANYTHING, text) for text in texts(shows.k.get(stream))]

    def note(self, entry: str, sent: Sent, says: Expected, draws: Draws) -> None:
        """Keeps the lines of one step. The lines that stand on every answer may name the call itself."""
        for shows, told in ((says.lines, says.told), (says.lines_of_all, says.told.of(SimpleNamespace(**sent.wire)))):
            for each in shows:
                for stream in STREAMS:
                    text = printed(each.k.get(stream), Expected(None, (), (), told))
                    self.wanted += [Line(entry, sent.text, stream, line, pattern(line, draws)) for line in text.splitlines()]

    def held(self, out: str, err: str) -> Iterator[tuple[str, str, Difference]]:
        """Each line that was asked for and never came, and each kind of line that came and nobody asked for."""
        for stream, text in zip(STREAMS, (out, err), strict=True):
            came = [line for line in dict.fromkeys(text.splitlines()) if line.strip()]
            wanted: dict[str, Line] = {}
            for line in self.wanted:
                if line.stream == stream:
                    wanted.setdefault(line.pattern, line)
            for shape, line in wanted.items():
                if not any(re.fullmatch(shape, each) for each in came):
                    yield line.entry, line.step, Difference(f"log, {stream}: the book says it prints {brief(line.text.replace(ANYTHING, '...'))}, and it does not")
            shapes = [*wanted, *(pattern(each, Draws()) for each in self.known[stream])]
            strange: dict[str, str] = {}
            for each in came:
                if not any(re.fullmatch(shape, each) for shape in shapes):
                    strange.setdefault(re.sub(r"[0-9a-f]*\d[0-9a-f]*", "#", each), each)
            for each in list(strange.values())[:TOLD]:
                yield "the log", "all the steps", Difference(f"log, {stream}: the app prints {brief(each)}, and the book does not say it", gap=True)


def texts(shape: Any) -> list[str]:
    """Every text a print may hold, its blanks open."""
    if isinstance(shape, words.Exact):
        return shape.of[0].splitlines()
    if isinstance(shape, words.Each):
        return [text for each in (*shape.of[1:], shape.k.get("empty")) for text in texts(each)]
    return [text for each in shape for text in texts(each)] if isinstance(shape, (tuple, list)) else []


def pattern(text: str, draws: Draws) -> str:
    """The line as a pattern, with the form of each value the app drew and has not shown."""
    text = draws.own(text)
    made = [ANYTHING, *draws.inside(text)]
    pieces = re.split("(" + "|".join(map(re.escape, made)) + ")", text)
    return "".join(".*" if each == ANYTHING else draws.forms[each] if each in made else re.escape(each) for each in pieces)


def of_the_run(entry: Any) -> bool:
    """Whether an entry is the start or the stop of the app, which a play meets once."""
    return entry.on is words.machine and entry.address in ("starts", "stops")


def judged(says: Expected) -> None:
    """Refuses a start or a stop whose answer is more than its lines and where it listens."""
    for shows in says.shows:
        if not isinstance(shows, words.Shows) or set(shows.k) - {"listens"}:
            raise Unsaid("a start that opens a page")
