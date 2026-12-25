"""The uses of an entry worth trying: a plain one, then each input at its limits and past them, one at a time."""

from collections.abc import Iterator
from typing import Any

from ostler import words
from ostler.layered import walking
from ostler.layered.links import core_of, root
from ostler.layered.play.asking import LEFT_OUT, TYPED, Asked, fits
from ostler.layered.play.draws import COUNTED_FROM, Unsaid, fitting
from ostler.layered.play.expecting import arounds
from ostler.layered.play.memory import Memory

ADDS = ("add", "write", "append", "add or change")
WIDE = "\N{GRINNING FACE}"
UNKNOWN = 7_000_000


class Picker:
    """Picks values for the inputs of the entries, a new one each time."""

    def __init__(self, ns: dict[str, Any], memory: Memory) -> None:
        self.ns, self.memory, self.number = ns, memory, 0

    def base(self, entry: Any) -> dict[str, Any]:
        out = {}
        for name, source in self.inputs(entry).items():
            asked = source.k.get("of")
            known = self.memory.known(asked) if self.points(entry, asked) else []
            out[name] = known[-1] if known else self.fresh(asked)
        return out

    def inputs(self, entry: Any) -> dict[str, words.From]:
        taken: dict[str, Any] = {}
        for around in arounds(self.ns, entry):
            taken.update(around.takes or {})
        taken.update(entry.takes or {})
        return {name: source for name, source in taken.items() if isinstance(source, words.From)}

    def points(self, entry: Any, asked: Any) -> bool:
        """Whether the input names a record that is there. An entry that adds one brings its own name for it."""
        wanted = root(asked)
        if not isinstance(wanted, words.Field):
            return False
        return bool(wanted.k.get("drawn")) or not (wanted.k.get("unique") and adds(self.ns, entry))

    def fresh(self, asked: Any) -> Any:
        """A value that fits the field and that no place holds."""
        self.number += 1
        wanted = root(asked) if isinstance(asked, words.Field) else asked
        if isinstance(wanted, type) and issubclass(wanted, words.Record):
            return {name: self.fresh(field) for name, field in vars(wanted).items() if isinstance(field, words.Field)}
        if not isinstance(wanted, words.Field):
            return f"word {self.number}"
        kind = wanted.of[0] if wanted.of else str
        if isinstance(kind, str):
            return wanted.of[self.number % len(wanted.of)]
        if isinstance(kind, list):
            return [self.fresh(kind[0])]
        if wanted.k.get("drawn"):
            return self.unknown(wanted)
        if kind is bool:
            return self.number % 2 == 0
        if kind in (int, float):
            least = wanted.k.get("least", 0)
            most = wanted.k.get("most", least + 1000)
            return kind(least + self.number % (most - least + 1))
        if kind is str:
            return self.text(wanted)
        raise Unsaid(f"an input of type {getattr(kind, '__name__', kind)}")

    def text(self, wanted: words.Field) -> str:
        if wanted.k.get("shape"):
            made = fitting(wanted.k["shape"], self.number)
            if not fits(wanted, made):
                raise Unsaid(f"a text of the form {wanted.k['shape']}")
            return made
        most = wanted.k.get("longest", 200)
        made = f"Word {self.number}"[-most:].strip()
        return made.ljust(wanted.k.get("least", 0), "x")

    def unknown(self, wanted: words.Field) -> Any:
        how, shape = wanted.k["drawn"], wanted.k.get("shape", "")
        number = UNKNOWN + self.number
        if how == "clock":
            return self.memory.draws.clock(shape)
        made = self.memory.draws.made(how, shape, number)
        return COUNTED_FROM + number if wanted.of[0] is int else made

    def varied(self, entry: Any) -> Iterator[Asked]:
        """Each other use of the entry. The plain values are picked again for each one, so ids stay true."""
        for name, source in self.inputs(entry).items():
            for why, value in self.values(name, source):
                sends = self.base(entry)
                sends[name] = value
                yield Asked(entry, sends, f"{source.k.get('name', name)} {why}")

    def values(self, name: str, source: words.From) -> Iterator[tuple[str, Any]]:
        place, asked = source.of[0], source.k.get("of")
        wanted = root(asked) if isinstance(asked, words.Field) else asked
        if place != "path":
            yield "left out", LEFT_OUT
        if not isinstance(wanted, words.Field):
            return
        kind = wanted.of[0] if wanted.of else str
        if wanted.k.get("drawn"):
            yield "that names nothing", self.fresh(wanted)
            if place == "path":
                yield "of another form", "nope"
            return
        if isinstance(kind, str):
            yield from ((f"`{one}`", one) for one in wanted.of)
            yield "of no listed value", "nope"
        elif kind is str:
            yield from texts(wanted, place)
        elif kind in (int, float):
            yield from numbers(wanted, place)
        elif kind is bool:
            yield from (("yes", True), ("no", False))
        if place == "body" and "starts" not in source.k:
            yield "that is null", None
            yield "of another type", 7 if kind is not int and kind is not float else "seven"


def texts(wanted: words.Field, place: str) -> Iterator[tuple[str, str]]:
    least, most = wanted.k.get("least", 0), wanted.k.get("longest")
    if place not in ("path", "argument"):
        yield "that is empty", ""
    if wanted.k.get("shape"):
        yield "of another form", "?"
        return
    if place in ("header", "cookie"):
        return
    if most:
        yield f"of {most} letters", "x" * most
        yield f"of {most + 1} letters", "x" * (most + 1)
        yield f"of {most} pictures", WIDE * most
    if least > 1:
        yield f"of {least} letters", "x" * least
        yield f"of {least - 1} letters", "x" * (least - 1)
    if place != "path":
        yield "of spaces", "   "
    if not most or most >= 12:
        yield "with spaces around it", "  in spaces "
    if not most or most >= 20:
        yield "with marks in it", "<b>\"it's\" & 5%</b>"


def numbers(wanted: words.Field, place: str) -> Iterator[tuple[str, Any]]:
    for fact, step in (("least", -1), ("most", 1)):
        if fact in wanted.k:
            yield f"of {wanted.k[fact]}", wanted.k[fact]
            yield f"of {wanted.k[fact] + step}", wanted.k[fact] + step
    if place in TYPED:
        yield "that is no number", "seven"


def adds(ns: dict[str, Any], entry: Any) -> bool:
    return any(move.does in ADDS for move in moves(ns, entry))


def moves(ns: dict[str, Any], entry: Any) -> list[Any]:
    core = core_of(entry)
    return [] if core is None else [move for move in walking.moves(core, ns) if hasattr(move, "does")]


def changes(ns: dict[str, Any], entry: Any) -> bool:
    return any(move.does not in walking.LOOKS for move in moves(ns, entry))


def deletes(ns: dict[str, Any], entry: Any) -> bool:
    return any(move.does in ("delete", "remove") for move in moves(ns, entry))


def drawn(asked: Any) -> bool:
    """Whether a value is a name the app drew for a record."""
    wanted = root(asked) if isinstance(asked, words.Field) else asked
    return isinstance(wanted, words.Field) and bool(wanted.k.get("drawn"))
