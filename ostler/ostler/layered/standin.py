from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ostler import words
from ostler.layered import walking
from ostler.layered.links import blank, inputs, many, root


class Row:
    """What a move answers: its facts by name, and by the field each one is."""

    def __init__(
        self,
        refused: bool = False,
        answer: Any = None,
        rows: Any = (),
        cols: dict[str, Any] | None = None,
        row: dict[str, Any] | None = None,
        late: bool = False,
    ):
        self.refused, self.answer, self.rows, self.reason, self.late, self.row, self.cols = (
            refused,
            answer,
            list(rows),
            "",
            late,
            row or {},
            cols or {},
        )

    def __getattr__(self, n: str) -> Any:
        if n[0] != "_" and n in self.__dict__.get("row", {}):
            return self.row[n]
        raise Gone(f"an answer that holds no {n}")

    def field(self, f: Any) -> tuple[bool, Any]:
        return next(
            ((True, self.row[name]) for name, v in self.cols.items() if v.of[0] is f and name in self.row),
            (False, None),
        )


class Gone(Exception):
    pass


def sample(f: Any, n: int = 0) -> Any:
    """A value of a field, the n-th one."""
    f = root(f)
    if isinstance(f, type) and issubclass(f, words.Record):
        return f(**{name: sample(v, n) for name, v in vars(f).items() if isinstance(v, words.Field)})
    if not isinstance(f, words.Field):
        return None
    if "like" in f.k:
        return f.k["like"]
    if isinstance(f.k.get("shape"), str) and re.match(r"\d{4}-\d\d-\d\d", f.k["shape"]):
        return f.k["shape"]
    kind = f.of[0] if f.of else str
    if isinstance(kind, str):
        return f.of[n % len(f.of)]
    if kind is bool:
        return bool(n % 2)
    if kind is int or kind is float:
        return kind(f.k.get("least", 1)) + n
    if isinstance(kind, list):
        return []
    return f"{n or ''}{f.__dict__.get('name', 'text')} given"[: f.k.get("longest", 99)]


def is_fixed(value: Any) -> bool:
    return isinstance(value, (str, int, float, bool))


def shown_columns(move_class: Any, cols: dict[str, Any]) -> list[str]:
    """The columns a move gives or changes."""
    used = list(
        walking.walk(
            list((move_class.gives or {}).values()) + list(many(getattr(move_class, "changes", ())))
        )
    )
    return [name for name, v in cols.items() if any(v is x for x in used)]


def key_names(move_class: Any, given: dict[str, Any], cols: dict[str, Any]) -> list[str]:
    """The inputs that pick the rows of a move."""
    place_name = move_class.to.at.of[1]
    takes = move_class.takes or {}
    taken = [
        b
        for v in takes.values()
        if isinstance(v, (str, dict))
        for b in (blank(v) if isinstance(v, str) else [name for name in v if v is move_class.takes.get("rows")])
    ]
    keys = dict.fromkeys([*blank(place_name if isinstance(place_name, str) else ""), *taken])
    fixed = {x for x, v in (takes.get("rows") or {}).items() if is_fixed(v)}
    return [name for name in keys if name in given and name not in fixed and (name in cols or name in blank(str(place_name)))]


def fixed_values(move_class: Any) -> dict[str, Any]:
    if not isinstance(move_class.takes, dict):
        return {}
    return {name: v for name, v in ((move_class.takes or {}).get("rows") or {}).items() if is_fixed(v)}


@dataclass
class Played:
    """One move being played: its class, the columns of its place and what it answers."""

    move_class: Any
    given: dict[str, Any]
    cols: dict[str, Any]
    shown: list[str]
    some: Any

    def shown_row(self, row: dict[str, Any]) -> Row:
        return Row(
            answer=self.some,
            cols={name: self.cols[name] for name in self.shown},
            row={name: row.get(name) for name in self.shown},
        )

    def named(self, row: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
        """The facts a move gives by name, from the rows it found."""
        gives = self.move_class.gives
        got: dict[str, Any] = {}
        for name, value in (gives or {}).items() if isinstance(gives, dict) else ():
            column = next((key for key, x in self.cols.items() if x is value), None)
            if column:
                got[name] = row.get(column)
            elif isinstance(value, (tuple, list)):
                got[name] = [self.shown_row(x) for x in rows]
            else:
                got[name] = f"{name} given"
        return got

    def told(self, rows: list[dict[str, Any]]) -> Row:
        facts = self.named(rows[0], rows) | {name: rows[0].get(name) for name in self.shown} if rows else {}
        return Row(
            answer=self.some,
            cols={name: self.cols[name] for name in self.shown},
            row=facts,
            rows=[self.shown_row(r) for r in rows],
        )


class Kept:
    """Every place of the book, as the moves say it behaves and nothing else. It lives as long as one check."""

    def __init__(self, sides: dict[Any, Any], who: str, person: Any):
        self.tables: dict[Any, list[dict[str, Any]]] = {}
        self.drawn, self.sides, self.who, self.person = 0, sides, who, person

    def play(self, move: Any) -> Row:
        move_class, given = type(move), vars(move)
        place = move_class.to
        names = [a for a in move_class.answers if a is not None]
        cols = {name: v for name, v in vars(place).items() if isinstance(v, words.Keeps)}
        shown = shown_columns(move_class, cols)
        keys = key_names(move_class, given, cols)
        nothing = next((a for a in names if a in ("nothing", 404)), None)
        some = next((a for a in names if a not in ("nothing", 404)), None)
        if move_class in self.sides:
            some = self.sides[move_class]
        writes = many(getattr(move_class, "changes", ()))
        table = self.tables.setdefault(place, [])
        if not cols:
            return Row(answer=some)
        if place.at.surface is not words.store and not writes and not table:
            table.append(self.seeded_row(cols, given, keys))
        fixed = fixed_values(move_class)
        hit = [
            r
            for r in table
            if all(r.get(name) == given.get(name) for name in keys) and all(r.get(name) == v for name, v in fixed.items())
        ]
        played = Played(move_class, given, cols, shown, some)
        if self.adds(move_class, writes, hit):
            row = self.new_row(given, cols, keys, writes)
            table.append(row)
            return played.told([row])
        if not hit and nothing is not None:
            return Row(answer=nothing)
        if move_class.does in ("delete", "remove"):
            self.tables[place] = [r for r in table if r not in hit]
        elif writes:
            for r in hit:
                r.update({name: v for name, v in given.items() if name in cols and name not in keys})
        return played.told(hit)

    def seeded_row(self, cols: dict[str, Any], given: dict[str, Any], keys: list[str]) -> dict[str, Any]:
        """The row that a thing outside is taken to hold already."""
        return {name: (self.who if v.of[0] is self.person else sample(v.of[0])) for name, v in cols.items()} | {
            name: given[name] for name in keys
        }

    def adds(self, move_class: Any, writes: Any, hit: list[dict[str, Any]]) -> bool:
        """Whether a write makes a new row."""
        place = move_class.to
        return bool(
            move_class.does in ("add", "write", "append", "send", "keep", "set")
            and writes
            and (
                move_class.does == "add"
                or any(isinstance(w.of[0], words.Field) and w.of[0].k.get("drawn") for w in writes)
                or not hit
                and (place.absent == "made" or place.absent is None and place.at.surface is words.file)
            )
        )

    def new_row(
        self, given: dict[str, Any], cols: dict[str, Any], keys: list[str], writes: Any
    ) -> dict[str, Any]:
        row = {name: given[name] for name in given if name in cols or name in keys}
        for written in writes:
            column = next(name for name, v in cols.items() if v is written)
            field = written.of[0]
            if column in row or not isinstance(field, words.Field):
                continue
            if field.k.get("drawn"):
                self.drawn += 1
                row[column] = f"{column} drawn {self.drawn}"
            elif "starts" in field.k:
                row[column] = field.k["starts"]
        return row


def answered(thing: Any, kept: Kept) -> Any:
    """What a core gets back for one thing it yields."""
    if isinstance(thing, type):
        thing = thing()
    if isinstance(thing, words.Core):
        return start(type(thing), vars(thing), kept)
    if isinstance(thing, words.Move):
        return kept.play(thing)
    if isinstance(thing, (words.Again, words.Until, words.AfterAnswer)):
        return answered(thing.of[0], kept)
    if isinstance(thing, words.ForEach):
        return Row(rows=[answered(thing.of[1](**(x if isinstance(x, dict) else {})), kept) for x in thing.of[0]])
    if isinstance(thing, (words.Wait, words.Emit)):
        return Row()
    if isinstance(thing, words.Field):
        return sample(thing, 1)
    if isinstance(thing, words.Between):
        return thing.of[0]
    if isinstance(thing, words.Pieces):
        return thing.k.get("starts")
    if isinstance(thing, words.Together):
        return [answered(x, kept) for x in thing.of][-1]
    raise Gone(f"{type(thing).__name__}, which this check does not play")


def start(core: Any, given: dict[str, Any], kept: Kept) -> Any:
    """Runs a core against the kept places and gives how it ends."""
    run = core().run(**{n: given.get(n) for n in inputs(core)})
    if not hasattr(run, "send"):
        return run
    back = None
    try:
        while True:
            back = answered(run.send(back), kept)
    except StopIteration as stop:
        return stop.value


def holds(r: Any, f: Any) -> tuple[bool, Any]:
    """The value a result carries for a field, alone, in a record or in a list of them."""
    for name, v in vars(type(r)).items():
        if name[0] == "_":
            continue
        x = getattr(r, name)
        if v is f:
            return True, x
        owner = f.__dict__.get("owner")
        if v is owner and isinstance(x, Row):
            return x.field(f)
        if isinstance(v, words.Field) and v.of and v.of[0] == [owner] and isinstance(x, list):
            return True, [y.field(f)[1] for y in x]
    return False, None
