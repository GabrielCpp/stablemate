"""The uses of an entry worth trying: a plain one, then each input at its limits and past them, one at a time."""
from __future__ import annotations

from collections.abc import Iterator
from itertools import islice, product
from typing import Any

from ostler import words
from ostler.layered import walking, wiring
from ostler.layered.links import core_of, held_runs, root
from ostler.layered.play.asking import LEFT_OUT, TYPED, WHOLE, Asked, fits, named_in_body, place_name, taken_in
from ostler.layered.play.draws import COUNTED_FROM, Unsaid, fitting
from ostler.layered.play.expecting import arounds
from ostler.layered.play.memory import KEPT_BY_THE_APP, Memory, usual
from ostler.layered.play.running import run

ADDS = ("add", "write", "append", "add or change")
WIDE = "\N{GRINNING FACE}"
UNKNOWN = 7_000_000


class Picker:
    """Picks values for the inputs of the entries, a new one each time."""

    def __init__(self, ns: dict[str, Any], memory: Memory) -> None:
        self.ns, self.memory, self.number = ns, memory, 0
        self.shared: set[str] = set()
        self.shared_gates: set[tuple[Any, Any]] = set()
        self.captured = list(captured(ns, memory))

    def base(self, entry: Any) -> dict[str, Any]:
        out = {}
        for name, source in self.inputs(entry).items():
            asked = source.k.get("of")
            if self.derived(entry, name, source):
                continue
            if source.of[0] == "argument" and "starts" in source.k and source.k["starts"] is None:
                out[name] = LEFT_OUT
                continue
            known = self.known(asked) if self.points(entry, asked) else []
            if source.of[0] == "argument" and "starts" not in source.k:
                known = [one for one in known if not (isinstance(one, (list, tuple)) and not one)]
            if known:
                out[name] = known[-1]
            elif source.of[0] == "argument" and "starts" in source.k and _numeric_start(source.k["starts"], asked):
                out[name] = accepted(source, source.k["starts"])
            else:
                out[name] = accepted(source, self.fresh(asked))
        if wiring.gates(self.ns, entry) and self._gate_end(entry, out) is not None:
            for candidate in self._gate_candidates(entry, out):
                if self._gate_end(entry, candidate) is None:
                    return candidate
        return out

    def _gate_end(self, entry: Any, sends: dict[str, Any]) -> type | None:
        gates = wiring.gates(self.ns, entry)
        if not gates:
            return None
        around = arounds(self.ns, entry)
        kept = self.memory.snapshot()
        given: dict[str, Any] = {}
        try:
            for core, lets in gates:
                for each in around:
                    taken, wrong = taken_in(each.takes or {}, sends)
                    given.update(taken)
                    if wrong is not None:
                        return wrong
                result = run(core, given, self.memory)
                if type(result) is not lets:
                    return type(result)
                given.update(vars(result))
            return None
        except Unsaid:
            return Unsaid
        finally:
            self.memory.restore(kept)

    def _gate_candidates(self, entry: Any, base: dict[str, Any]) -> Iterator[dict[str, Any]]:
        around_names = {name for each in arounds(self.ns, entry) for name in (each.takes or {})}
        choices: list[tuple[str, list[Any]]] = []
        for name, source in self.inputs(entry).items():
            if name not in around_names or self.derived(entry, name, source):
                continue
            asked = source.k.get("of")
            values = list(reversed(self.known(asked))) if self.points(entry, asked) else []
            if values:
                choices.append((name, values))
        if not choices:
            return
        names = [name for name, _ in choices]
        for combo in islice(product(*(values for _, values in choices)), 50):
            yield {**base, **dict(zip(names, combo, strict=True))}

    def derived(self, entry: Any, name: str, source: words.From) -> bool:
        """Whether an input is the text of a body whose names the entry takes too."""
        return source.of[0] == "body" and place_name(name, source) == WHOLE and bool(named_in_body(self.inputs(entry)))

    def known(self, asked: Any) -> list[Any]:
        """The values of a field that a thing outside names, then those that a place of the app holds."""
        return [*(value for field, value in self.captured if root(field) is root(asked)), *self.memory.known(asked)]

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
            if wanted is dict:
                return {}
            if wanted is bool:
                return self.number % 2 == 0
            if wanted in (int, float):
                return wanted(self.number)
            if wanted is bytes:
                return f"word {self.number}".encode()
            return f"word {self.number}"
        kind = wanted.of[0] if wanted.of else str
        if isinstance(kind, str):
            return wanted.of[self.number % len(wanted.of)]
        if isinstance(kind, list):
            count = max(1, wanted.k.get("least", 1))
            return [self.fresh(kind[0]) for _ in range(count)]
        if wanted.k.get("drawn"):
            return self.unknown(wanted)
        if kind is bool:
            return self.number % 2 == 0
        if kind in (int, float):
            least = wanted.k.get("least")
            most = wanted.k.get("most")
            low = least if least is not None else (1 if most is None or most >= 1 else most)
            span = 1000 if wanted.k.get("unique") else 4
            high = low + span if most is None else min(most, low + span)
            if high <= low:
                return kind(low)
            if kind is float and high - low < 1:
                return kind(low + ((self.number - 1) % 5) * (high - low) / 4)
            return kind(low + (self.number - 1) % (high - low + 1))
        if kind is str:
            return self.text(wanted)
        if kind is bytes:
            return self.text(wanted).encode()
        if kind is dict:
            return {}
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
            tries = list(refused(source) if self.derived(entry, name, source) else self.values(name, source))
            if name not in (entry.takes or {}):
                tries = [one for one in tries if one[1] is LEFT_OUT or name not in self.shared]
                self.shared.add(name)
            for why, value in tries:
                sends = self.base(entry)
                sends[name] = value
                yield Asked(entry, sends, f"{source.k.get('name', name)} {why}")
        yield from self._gate_refusals(entry)

    def _gate_refusals(self, entry: Any) -> Iterator[Asked]:
        gates = wiring.gates(self.ns, entry)
        if not gates:
            return
        own_answers = set(getattr(entry, "answers", None) or {})
        wanted: dict[type, Any] = {}
        for core, lets in gates:
            for end in core.results:
                if end is lets:
                    continue
                if end not in own_answers and (core, end) in self.shared_gates:
                    continue
                wanted.setdefault(end, core)
        if not wanted:
            return
        base = self.base(entry)
        for candidate in self._gate_candidates(entry, base):
            hit = self._gate_end(entry, candidate)
            if hit in wanted:
                core = wanted.pop(hit)
                if hit not in own_answers:
                    self.shared_gates.add((core, hit))
                yield Asked(entry, candidate, f"refused by {hit.__name__}")
                if not wanted:
                    return

    def values(self, name: str, source: words.From) -> Iterator[tuple[str, Any]]:
        place, asked = source.of[0], source.k.get("of")
        wanted = root(asked) if isinstance(asked, words.Field) else asked
        if place != "path":
            yield "left out", LEFT_OUT
        if not isinstance(wanted, words.Field):
            return
        yield from ((f"like `{one}`", one) for one in examples(source) if one.strip() or place not in ("path", "argument"))
        kind = wanted.of[0] if wanted.of else str
        if wanted.k.get("drawn"):
            yield "that names nothing", self.fresh(wanted)
            if place == "path" or "wrong" in source.k:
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
        if place == "body" and "starts" not in source.k and source.k.get("name") != WHOLE:
            yield "that is null", None
            yield "of another type", 7 if kind is not int and kind is not float else "seven"


def refused(source: words.From) -> Iterator[tuple[str, Any]]:
    """The bodies that the rule of an input gives as its examples and makes nothing of."""
    check = source.k.get("check")
    yield from ((f"like {one!r}", one) for one in examples(source, (str, bytes)) if check and check(one) is None)


def examples(source: words.From, kinds: tuple[type, ...] = (str,)) -> list[Any]:
    """The values that the rule of an input gives as its examples, of the kinds that are asked for."""
    given = [example[0] for example in getattr(source.k.get("check"), "examples", ())]
    return [one[0] for one in given if len(one) == 1 and isinstance(one[0], kinds)]


def accepted(source: words.From, value: Any) -> Any:
    """The value, or the first example of the input's rule when the rule makes nothing of the value."""
    check = source.k.get("check")
    if check is None or not isinstance(value, (str, bytes, dict, list)):
        return value
    asked = source.k.get("of")
    wanted = root(asked) if isinstance(asked, words.Field) else asked
    if source.of[0] in TYPED and isinstance(wanted, words.Field) and wanted.of and isinstance(wanted.of[0], list):
        items = value if isinstance(value, list) else [value]
        least = max(1, wanted.k.get("least", 1))
        if len(items) >= least and all(isinstance(item, str) and check(item) is not None for item in items):
            return items
        passing = [one for one in examples(source, (str,)) if check(one) is not None]
        if passing:
            return [passing[index % len(passing)] for index in range(least)]
        return value
    kind = str if source.of[0] in TYPED else type(value)
    if isinstance(value, kind) and check(value):
        return value
    return next((one for one in examples(source, (kind,)) if check(one)), value)


def other_accepted(source: words.From, first: Any) -> Any | None:
    """Another example of the input's rule that passes and differs from `first`."""
    check = source.k.get("check")
    if check is None:
        return None
    asked = source.k.get("of")
    wanted = root(asked) if isinstance(asked, words.Field) else asked
    if source.of[0] in TYPED and isinstance(wanted, words.Field) and wanted.of and isinstance(wanted.of[0], list):
        least = max(1, wanted.k.get("least", 1))
        for one in examples(source, (str,)):
            candidate = [one] * least
            if check(one) is not None and candidate != first:
                return candidate
        return None
    kind = str if source.of[0] in TYPED else type(first)
    return next((one for one in examples(source, (kind,)) if check(one) and one != first), None)


def captured(ns: dict[str, Any], memory: Memory) -> Iterator[tuple[Any, Any]]:
    """Each value that the usual answer of a thing outside holds, with its field."""
    for move in wiring.sub_of(ns, words.Move):
        if is_outside(move) and usual(move) is not None:
            try:
                reply, *_ = memory.outside.answered(move, usual(move))
            except Unsaid:
                continue
            yield from (pair for pair in reply.fields if pair[1] is not None)


def is_outside(move: Any) -> bool:
    return move.to is not None and move.to.at.surface.name not in KEPT_BY_THE_APP


def outside(ns: dict[str, Any], core: Any) -> Iterator[tuple[Any, Any]]:
    """Each answer, beside the usual one, of each thing outside that a core asks."""
    for move in dict.fromkeys(walking.moves(core, ns)):
        if hasattr(move, "does") and is_outside(move):
            yield from ((move, answer) for answer in move.answers if answer != usual(move))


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


def meets(ns: dict[str, Any], entry: Any, look: Any) -> bool:
    """Whether a read uses a place that an entry changes, one inside it, or one that holds it."""
    changed = {move.to for move in moves(ns, entry) if move.does not in walking.LOOKS}
    cores = [core_of(look), *(way.core for way in held_runs(look)), *(gate for gate, _ in wiring.gates(ns, look))]
    used = {move.to for core in cores if core is not None for move in walking.moves(core, ns) if hasattr(move, "does")}
    return any(one in held_in(other) or other in held_in(one) for one in changed for other in used)


def held_in(place: Any) -> Iterator[Any]:
    while place is not None:
        yield place
        place = getattr(place.at, "k", {}).get("inside")


def deletes(ns: dict[str, Any], entry: Any) -> bool:
    return any(move.does in ("delete", "remove") for move in moves(ns, entry))


def _numeric_start(value: Any, asked: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(asked, words.Field) or fits(asked, value))


def drawn(asked: Any) -> bool:
    """Whether a value is a name the app drew for a record."""
    wanted = root(asked) if isinstance(asked, words.Field) else asked
    return isinstance(wanted, words.Field) and bool(wanted.k.get("drawn"))
