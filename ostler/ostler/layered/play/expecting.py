"""What the book says one use of an entry ends in, and what that end shows."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from ostler import words
from ostler.layered import wiring
from ostler.layered.links import core_of
from ostler.layered.play.asking import Asked, taken_in
from ostler.layered.play.draws import Unsaid
from ostler.layered.play.memory import Memory
from ostler.layered.play.running import run
from ostler.layered.play.showing import Told, freed


@dataclass
class Expected:
    end: type | None
    shows: tuple[words.Shows, ...]
    adds: tuple[words.Shows, ...]
    told: Told
    lines: tuple[words.Shows, ...] = ()
    """What the end prints beside its answer, on a surface that is no command."""
    lines_of_all: tuple[words.Shows, ...] = ()
    """What every such answer prints."""

    def fact(self, name: str) -> Any:
        """One fact of the answer. What the entry says itself wins."""
        for shows in (*self.shows, *self.adds):
            if name in shows.k:
                if isinstance(shows.k[name], (words.assumed, words.asked)):
                    raise Unsaid(f"the {name} of an answer that the book only assumes")
                return shows.k[name]
        return None

    def on(self, surface: str) -> "Expected":
        """What the answer shows on the surface that was used."""
        return replace(self, shows=tuple(one for one in self.shows if one.of[0].name == surface),
                       adds=tuple(one for one in self.adds if one.of[0].name == surface))

    def own(self, name: str) -> dict[str, Any]:
        """What the end says itself, without what an Around adds."""
        return {each: value for shows in self.shows for each, value in (shows.k.get(name) or {}).items()}

    def merged(self, name: str) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for shows in (*self.adds, *self.shows):
            out.update(shows.k.get(name) or {})
        return out


def arounds(ns: dict[str, Any], entry: Any) -> list[Any]:
    return [around for around in wiring.sub_of(ns, words.Around) if wiring.covers(around, entry)]


def shows_of(ns: dict[str, Any], entry: Any, end: type) -> tuple[words.Shows, ...]:
    for told in (entry, *arounds(ns, entry)):
        answer = (getattr(told, "answers", None) or {}).get(end)
        if answer is not None:
            return answer if isinstance(answer, tuple) else (answer,)
    if end in (getattr(entry, "says_nothing_on", None) or ()):
        return ()
    raise Unsaid(f"the answer of {entry.__name__} when it ends in {end.__name__}")


def apart(entry: Any, says: Expected) -> Expected:
    """The answer without the lines it prints beside it, which stand in the log of the app."""
    def prints(shows: Any) -> bool:
        return isinstance(shows, words.Shows) and shows.of[0] is words.command and entry.on is not words.command

    def split(shows: tuple[Any, ...]) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
        return tuple(each for each in shows if not prints(each)), tuple(each for each in shows if prints(each))

    (shown, lines), (added, lines_of_all) = split(says.shows), split(says.adds)
    return Expected(says.end, shown, added, says.told, lines, lines_of_all)


def expected(ns: dict[str, Any], asked: Asked, memory: Memory) -> Expected:
    entry = asked.instead or asked.entry
    around = arounds(ns, entry)
    adds = (*(each for a in around for each in words.many(getattr(a, "adds", None))), *asked.adds)
    free = freed(entry).union(*(freed(a) for a in around))
    given: dict[str, Any] = dict(asked.given)
    ends: list[Any] = []

    def says(gives: tuple[words.Shows, ...], beside: tuple[words.Shows, ...]) -> Expected:
        return apart(entry, Expected(None, gives, beside, Told(ends[::-1], given, memory, free=free)))

    if asked.gives and not (asked.instead or asked.gated):
        return says(asked.gives, ())

    def ended(end: type) -> Expected:
        return apart(entry, Expected(end, shows_of(ns, entry, end), adds, Told(ends[::-1], given, memory, free=free)))

    if asked.before_gate and asked.ends is not None:
        return ended(asked.ends)
    for core, lets in wiring.gates(ns, entry):
        for each in around:
            taken, wrong = taken_in(each.takes or {}, asked.sends)
            given.update(taken)
            if wrong is not None:
                return ended(wrong)
        ends.append(run(core, given, memory))
        if type(ends[-1]) is not lets:
            return ended(type(ends[-1]))
        given.update(vars(ends[-1]))
    if asked.gives:
        return says(asked.gives, adds if asked.instead else ())
    if asked.ends is not None:
        return ended(asked.ends)
    taken, wrong = taken_in(entry.takes or {}, asked.sends)
    given.update(taken)
    if wrong is not None:
        return ended(wrong)
    core = core_of(entry)
    if core is None:
        return says(words.many(entry.gives), adds)
    ends.append(run(core, given, memory))
    return ended(type(ends[-1]))

