from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Any

from ostler import words
from ostler.layered import walking
from ostler.layered.links import Way, blank, fname, inputs, many, root, said, ways
from ostler.layered.standin import Gone, Kept, holds, sample, start

__all__ = ["Gone", "Kept", "chains", "holds", "one_chain", "sample", "start"]

PERSON = "person 1"
OTHER_PERSON = "person 2"


@dataclass
class Book:
    """The ways of a book that can be played, with the moves of each."""

    ns: dict[str, Any]
    ways: list[Way]
    moves: dict[Way, list[Any]]


def writes(move: Any) -> bool:
    return bool(getattr(move, "changes", ()))


def keeps_rows(place: Any) -> bool:
    return any(isinstance(v, words.Keeps) for v in vars(place).values())


def kept_places(book: Book, way: Way, written: bool) -> set[Any]:
    """The places a way writes, or those it only reads."""
    return {move.to for move in book.moves[way] if move.to and writes(move) is written and keeps_rows(move.to)}


def adds_row(move: Any) -> bool:
    return move.does == "add" or any(
        isinstance(c.of[0], words.Field) and c.of[0].k.get("drawn") and move.does not in ("delete", "change")
        for c in many(getattr(move, "changes", ()))
    )


def makes(book: Book, way: Way) -> bool:
    return any(adds_row(move) for move in book.moves[way])


def side_moves(book: Book, way: Way) -> list[Any]:
    """The library calls that may end more than one way."""
    return [
        move
        for move in book.moves[way]
        if not keeps_rows(move.to)
        and len([x for x in move.answers if x is not None]) > 1
        and move.to.at.surface is words.library
    ]


def playable(ns: dict[str, Any]) -> Book:
    played = [w for w in ways(ns) if all(said(w.core).get(n) is not None for n in inputs(w.core))]
    return Book(ns, played, {w: list(dict.fromkeys(walking.moves(w.core, ns))) for w in played})


def added_places(book: Book) -> set[Any]:
    return {move.to for w in book.ways if makes(book, w) for move in book.moves[w] if writes(move)}


def follows(book: Book, first: Way, second: Way, added: set[Any]) -> bool:
    """Whether what the second way does can depend on what the first one wrote."""
    wrote = kept_places(book, first, True)
    if first is second or not (wrote & (kept_places(book, second, False) | kept_places(book, second, True))):
        return False
    if kept_places(book, second, True) and not makes(book, first):
        return False
    if not makes(book, first) and wrote & added:
        return False
    return second.entry.on is not words.clock


def gate_fields(ns: dict[str, Any], way: Way) -> dict[Any, Any]:
    return {
        attr: field
        for _, result in words.gates(ns, way.entry)
        for attr, field in vars(result).items()
        if isinstance(field, words.Field)
    }


def person_of(ns: dict[str, Any], first: Way, second: Way) -> Any:
    """The field that says who is calling, when a gate brings one."""
    first_fields, second_fields = (gate_fields(ns, way) for way in (first, second))
    return next(iter(second_fields.values()), next(iter(first_fields.values()), None))


def pair_chains(book: Book, first: Way, second: Way) -> list[tuple[Way, Way, str, str]]:
    person = person_of(book.ns, first, second)
    sides = list(dict.fromkeys(side_moves(book, first) + side_moves(book, second)))
    out = []
    for pick in itertools.product(*[[x for x in move.answers if x is not None] for move in sides]):
        label = "".join(f", with {move.to.__name__} {p}" for move, p in zip(sides, pick))
        outcome = one_chain(book, first, second, person, dict(zip(sides, pick)))
        out.append((first, second, label, outcome))
    return out


def chains(ns: dict[str, Any]) -> list[tuple[Way, Way, str, str]]:
    """Each pair of ways where one writes what the other meets, and what the second one then gives."""
    book = playable(ns)
    added = added_places(book)
    out = []
    for first in book.ways:
        if not kept_places(book, first, True):
            continue
        for second in book.ways:
            if follows(book, first, second, added):
                out += pair_chains(book, first, second)
    return out


def filled(way: Way, who: str, n: int, person: Any) -> dict[str, Any]:
    """Inputs for a way, where the person is who and every other value is a sample."""
    return {
        name: who
        if person is not None and root(said(way.core)[name]) is person
        else sample(said(way.core)[name], 0 if isinstance(way.given.get(name), words.Field) else n)
        for name in inputs(way.core)
    }


def addressed(way: Way) -> list[str]:
    """The inputs that the caller names, so they can point at what an earlier way made."""
    takes = way.entry.takes
    return [
        n
        for n in inputs(way.core)
        if n in blank(way.entry.address)
        or isinstance(takes.get(n), words.From)
        and takes[n].of[0] in ("path", "query", "message", "cookie")
    ]


def seed_tables(book: Book, first: Way, second: Way, person: Any, kept: Kept) -> None:
    """A row in each kept place, for a first way that adds none."""
    for move in dict.fromkeys(each for each in book.moves[first] + book.moves[second] if each.to):
        cols = {name: keeps for name, keeps in vars(move.to).items() if isinstance(keeps, words.Keeps)}
        if cols and not kept.tables.get(move.to):
            fields = said(first.core)
            kept.tables[move.to] = [
                {name: PERSON if keeps.of[0] is person else sample(keeps.of[0]) for name, keeps in cols.items()}
                | {name: sample(fields[name]) for name in blank(str(move.to.at.of[1])) if name in fields}
            ]


@dataclass
class Chain:
    """The first way as it was played, and the links found from it to what follows."""

    first_way: Way
    person: Any
    sent: dict[str, Any]
    result: Any
    link: list[str]

    def feed(self, way: Way, who: str) -> dict[str, Any]:
        """Inputs for a later way, with what the first result and the first inputs carry over."""
        given = filled(way, who, 2, self.person)
        for name in inputs(way.core):
            field = root(said(way.core)[name])
            if not isinstance(field, words.Field) or field is self.person:
                continue
            found, value = holds(self.result, field)
            if found and name in addressed(way):
                given[name] = value
                self.link.append(f"{fname(field)} from {type(self.result).__name__}")
            elif name in addressed(way):
                same = next(
                    (x for x in inputs(self.first_way.core) if root(said(self.first_way.core)[x]) is field),
                    None,
                )
                if same:
                    given[name] = self.sent[same]
                    self.link.append(f"the same {fname(field)}")
        return given

    def ending(self, result: Any, way: Way, given: dict[str, Any]) -> str:
        """The name of a result, with each value that comes back as it was sent."""
        echoed = [
            fname(field)
            for n in inputs(way.core)
            if not isinstance(way.given.get(n), words.Field) and n not in addressed(way)
            for field in [root(said(way.core)[n])]
            if isinstance(field, words.Field) and field is not self.person and not field.k.get("drawn")
            for found, value in [holds(result, field)]
            if found and (value == given[n] or isinstance(value, list) and given[n] in value)
        ]
        return ", ".join([type(result).__name__] + [f"{x} as sent" for x in dict.fromkeys(echoed)])


def reads_after(book: Book, way: Way, first: Way, second: Way) -> bool:
    """Whether a third way only reads what the second one wrote."""
    wrote = {move.to for move in book.moves[second] if writes(move)}
    return not (
        way in (first, second)
        or way.entry.on is words.clock
        or not addressed(way)
        or any(writes(move) for move in book.moves[way])
        or not {move.to for move in book.moves[way]} & wrote
    )


def later_readings(book: Book, chain: Chain, second: Way, given: dict[str, Any], kept: Kept) -> str:
    if not any(writes(move) for move in book.moves[second]):
        return ""
    line = ""
    for reader in book.ways:
        if reads_after(book, reader, chain.first_way, second):
            result = start(reader.core, chain.feed(reader, PERSON), kept)
            line += f"; then {reader} gives {chain.ending(result, second, given)}"
    return line


def as_another_person(book: Book, chain: Chain, second: Way, sides: dict[Any, Any]) -> str:
    """What the second way gives someone who did not do the first."""
    person = chain.person
    if not (
        person is not None
        and makes(book, chain.first_way)
        and any(root(said(second.core)[n]) is person for n in inputs(second.core))
    ):
        return ""
    kept = Kept(sides, PERSON, person)
    chain.result = start(chain.first_way.core, chain.sent, kept)
    kept.who = OTHER_PERSON
    result = start(second.core, chain.feed(second, OTHER_PERSON), kept)
    return f"; another person gets {type(result).__name__}"


def first_inputs(book: Book, first: Way, person: Any) -> dict[str, Any]:
    made = makes(book, first)
    sent = filled(first, PERSON, 0 if made else 1, person)
    if not made:
        sent |= {n: sample(said(first.core)[n]) for n in addressed(first)}
    return sent


def one_chain(book: Book, first: Way, second: Way, person: Any, sides: dict[Any, Any]) -> str:
    """Plays one way, then another on what it left, and says what comes of it."""
    try:
        kept = Kept(sides, PERSON, person)
        if not makes(book, first):
            seed_tables(book, first, second, person, kept)
        sent = first_inputs(book, first, person)
        result = start(first.core, sent, kept)
        if not any(kept.tables.values()):
            return f"{type(result).__name__}, which keeps nothing"
        chain = Chain(first, person, sent, result, [])
        given = chain.feed(second, PERSON)
        if addressed(second) and not chain.link:
            return f"NO LINK: {type(result).__name__} brings nothing that {second} takes"
        by = f"by {', '.join(dict.fromkeys(chain.link))}: " if chain.link else ""
        line = chain.ending(start(second.core, given, kept), first, sent)
        line += later_readings(book, chain, second, given, kept)
        line += as_another_person(book, chain, second, sides)
        return by + line
    except Gone as gone:
        return f"NOT PLAYED: it needs {gone}"
