"""What every place of a book holds while it is played, as its moves say it and nothing else."""

import copy
import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import cmp_to_key
from pathlib import Path
from typing import Any

from ostler import words
from ostler.layered.links import blank, many, root
from ostler.layered.play.draws import Draws, Unsaid

EMPTY = "nothing"
TAKEN = "taken"
KEPT_BY_THE_APP = ("store", "file")
FIXED = (str, int, float)
PICKS = ("read", "list", "change", "delete", "move", "lend", "set")


def columns(place: Any) -> dict[str, words.Keeps]:
    return {name: value for name, value in vars(place).items() if isinstance(value, words.Keeps)}


def name_of(place: Any, kept: Any) -> str:
    return next(name for name, value in vars(place).items() if value is kept)


class Reply:
    """The answer of a move: its values by name, and by the field each one is."""

    def __init__(self, answer: Any = None, *, refused: bool = False, values: Mapping[str, Any] | None = None,
                 fields: Iterable[tuple[Any, Any]] = (), rows: Iterable["Reply"] = (), reason: str = "") -> None:
        self.answer, self.refused, self.late, self.reason = answer, refused, False, reason
        self.values, self.fields, self.rows = dict(values or {}), list(fields), list(rows)

    def __getattr__(self, name: str) -> Any:
        if name[0] != "_" and name in self.__dict__.get("values", {}):
            return self.values[name]
        raise Unsaid(f"an answer read by .{name}, which it does not give")

    def field(self, wanted: Any) -> Any:
        for field, value in self.fields:
            if field is wanted or root(field) is root(wanted):
                return value
        raise Unsaid(f"the field {root(wanted).__dict__.get('name')} of an answer that does not give it")


@dataclass
class Call:
    """One use of a thing outside: the move, the answer it got, and the capture that holds that answer."""

    move: words.Move
    picked: Any = None
    capture: Path | None = None


class Memory:
    def __init__(self, book: Path) -> None:
        self.book = book
        self.draws = Draws()
        self.tables: dict[type, list[dict[str, Any]]] = {}
        self.told: dict[Any, Any] = {}
        self.sent: list[Call] = []
        self.settings: dict[Any, Any] = {}

    def snapshot(self) -> tuple[Any, ...]:
        return copy.deepcopy(self.tables), self.draws.count, self.draws.last, len(self.sent)

    def restore(self, kept: tuple[Any, ...]) -> None:
        self.tables, self.draws.count, self.draws.last = copy.deepcopy(kept[0]), kept[1], kept[2]
        del self.sent[kept[3] :]

    def settle(self) -> None:
        """Puts the app's own values where stand-ins were, at the end of a step."""
        for rows in self.tables.values():
            for row in rows:
                row.update({name: self.draws.own(value) for name, value in row.items()})
        self.draws.forget()

    def setting(self, wanted: words.Setting) -> Any:
        if wanted in self.settings:
            return self.settings[wanted]
        if "starts" in wanted.k:
            return wanted.k["starts"]
        raise Unsaid(f"a setting the stack does not give, read from {wanted.k['sources'][0]}")

    def known(self, field: Any) -> list[Any]:
        """Every value of one field that stands in a place, the newest last."""
        out = []
        for place, rows in self.tables.items():
            for name, kept in columns(place).items():
                if root(kept.of[0]) is root(field):
                    out += [row[name] for row in rows if row.get(name) is not None]
        return [value for value in dict.fromkeys(out) if not self.draws.inside(str(value))]

    def play(self, move: words.Move) -> Reply:
        kind: Any = type(move)
        surface = kind.to.at.surface.name
        if surface not in KEPT_BY_THE_APP:
            return self._outside(move)
        if kind.to in self.told and self.told[kind.to] is None:
            return self._silent(kind)
        return self._kept(move)

    def _silent(self, kind: Any) -> Reply:
        told = kind.answers.get(None)
        if told in kind.answers:
            return Reply(told)
        return Reply(None, refused=told != "ignored")

    def _outside(self, move: words.Move) -> Reply:
        """A thing outside answers with the capture of the answer the play picked for it."""
        kind: Any = type(move)
        call = Call(move)
        self.sent.append(call)
        picked = self.told.get(kind, usual(kind))
        if picked is None or picked not in kind.answers:
            return self._silent(kind)
        call.picked = picked
        reply, call.capture = self.answered(kind, picked)
        return reply

    def answered(self, kind: Any, picked: Any) -> tuple[Reply, Path]:
        """One answer of a thing outside, as its capture holds it."""
        said = kind.answers[picked]
        captured = capture_of(said)
        if captured is None:
            raise Unsaid(f"{kind.__name__} answered {picked!r}, which holds no capture")
        file = self.book / captured
        if not file.is_file():
            raise Unsaid(f"{captured}, which the book does not hold")
        told = body_of(file)
        kept = columns(kind.to)
        given = {name: value for name, value in (kind.gives or {}).items()} if isinstance(kind.gives, dict) else {}
        reached = [(column.of[0], at_path(told, path_of(kind.to, column))) for column in kept.values()]
        values = {name_of(kind.to, column): value for column, (_, value) in zip(kept.values(), reached)}
        for name, value in given.items():
            if isinstance(value, type):
                values[name] = told if value is not str or isinstance(told, str) else json.dumps(told)
            elif isinstance(value, words.Keeps):
                values.setdefault(name, at_path(told, path_of(kind.to, value)))
        if isinstance(said, words.refused):
            return Reply(picked, refused=True, values=values, fields=reached, reason=reason_of(said, told)), file
        return Reply(picked, values=values, fields=reached), file

    def _kept(self, move: words.Move) -> Reply:
        kind: Any = type(move)
        given = dict(vars(move))
        place = kind.to
        table = self.tables.setdefault(place, [])
        if kind.does in ("add", "write", "append"):
            return self._written(kind, given, table)
        if kind.does == "add or change":
            hit = self._picked(kind, given, table)
            return self._changed(kind, given, hit) if hit else self._written(kind, given, table)
        if kind.does not in PICKS:
            raise Unsaid(f"{kind.__name__}, which does `{kind.does}`")
        hit = self._picked(kind, given, table)
        if not hit and EMPTY in kind.answers:
            return Reply(EMPTY)
        if kind.does == "delete":
            self.tables[place] = [row for row in table if not any(row is gone for gone in hit)]
            return self._told(kind, hit)
        if getattr(kind, "changes", None) is not None:
            return self._changed(kind, given, hit)
        return self._told(kind, hit)

    def _written(self, kind: Any, given: dict[str, Any], table: list[dict[str, Any]]) -> Reply:
        cols = columns(kind.to)
        if kind.does != "add":
            old = [row for row in table if all(row.get(name) == given.get(name) for name in self._keys(kind, given))]
            if old and kind.does == "write":
                return self._changed(kind, given, old)
            if kind.does == "append":
                raise Unsaid(f"{kind.__name__}, which adds at the end of a file")
        row: dict[str, Any] = dict.fromkeys(cols)
        row.update({name: value for name, value in given.items() if name in cols or name in blanks(kind.to)})
        for column in many(kind.changes):
            name = name_of(kind.to, column)
            field = column.of[0]
            if name in given or not isinstance(field, words.Field):
                continue
            if root(field).k.get("drawn"):
                row[name] = self.draws.draw(field)
            elif "starts" in root(field).k:
                row[name] = root(field).k["starts"]
        for name, column in cols.items():
            if (column.k.get("unique") or root(column.of[0]).k.get("unique")) and any(
                other.get(name) == row[name] and row[name] is not None for other in table
            ):
                if TAKEN in kind.answers:
                    return Reply(TAKEN)
                raise Unsaid(f"{kind.__name__} with a {name} that is there, and no answer `taken`")
        table.append(row)
        return self._told(kind, [row])

    def _changed(self, kind: Any, given: dict[str, Any], hit: list[dict[str, Any]]) -> Reply:
        keys = self._keys(kind, given)
        for row in hit:
            for column in many(kind.changes):
                name = name_of(kind.to, column)
                if name in given and name not in keys:
                    row[name] = given[name]
                elif isinstance(column.of[0], words.Field) and root(column.of[0]).k.get("drawn") and name not in given:
                    row[name] = self.draws.draw(column.of[0])
        return self._told(kind, hit)

    def _keys(self, kind: Any, given: Mapping[str, Any]) -> list[str]:
        """The given names that pick rows."""
        cols = columns(kind.to)
        takes = kind.takes if isinstance(kind.takes, dict) else {}
        rows = getattr(kind, "rows", None)
        if isinstance(takes.get("rows"), dict):
            return [name for name, value in takes["rows"].items() if name in cols and not isinstance(value, FIXED)]
        if rows is not None and not isinstance(rows, words.Listed):
            return [name_of(kind.to, row) for row in many(rows)]
        if isinstance(rows, words.Listed):
            return [name_of(kind.to, one) for one in many(rows.k.get("of")) if isinstance(one, words.Keeps)]
        scope = blanks(kind.to)
        if scope:
            return [name for name in given if name in scope]
        changes = {name_of(kind.to, column) for column in many(getattr(kind, "changes", None))}
        return [name for name in given if name in cols and (kind.does != "change" or name not in changes)]

    def _picked(self, kind: Any, given: dict[str, Any], table: list[dict[str, Any]]) -> list[dict[str, Any]]:
        fixed = kind.takes.get("rows") if isinstance(kind.takes, dict) else None
        fixed = {n: v for n, v in fixed.items() if isinstance(v, FIXED)} if isinstance(fixed, dict) else {}
        keys = [name for name in self._keys(kind, given) if name in given]
        hit = [
            row
            for row in table
            if all(row.get(name) == given[name] for name in keys) and all(row.get(n) == v for n, v in fixed.items())
        ]
        asked = getattr(kind, "only_if", None)
        if asked is not None:
            hit = [row for row in hit if self._holds(kind, asked, row, given)]
        listed = getattr(kind, "rows", None)
        return self._listed(kind, listed, hit, given) if isinstance(listed, words.Listed) else hit

    def _listed(self, kind: Any, listed: words.Listed, rows: list[dict[str, Any]], given: dict[str, Any]) -> list[Any]:
        for one in many(listed.k.get("of")):
            if not isinstance(one, words.Keeps):
                rows = [row for row in rows if self._holds(kind, one, row, given)]
        order = [*many(listed.k.get("by")), *(many(listed.k.get("ties")) if listed.k.get("ties") != "any" else ())]
        sorts = [(name, way) for name, _, way in (text.partition(" ") for text in order if text != "as given")]

        def value(row: Mapping[str, Any], name: str) -> Any:
            if name in row:
                return self.draws.own(row[name])
            raise Unsaid(f"{kind.__name__}, whose rows are ordered by {name}")

        def before(one: Mapping[str, Any], other: Mapping[str, Any]) -> int:
            for name, way in sorts:
                left, right = _ranked(value(one, name)), _ranked(value(other, name))
                if left != right:
                    return (-1 if left < right else 1) * (-1 if way == "down" else 1)
            return 0

        rows = sorted(rows, key=cmp_to_key(before))
        after = listed.k.get("after")
        if after is not None:
            name = next((n for n, v in kind.takes.items() if v is after), None)
            last = given.get(name) if name else None
            if last not in (None, ""):
                if len(sorts) != 1:
                    raise Unsaid(f"{kind.__name__}, which goes on after several values")
                (by, way) = sorts[0]
                rows = [r for r in rows if (_ranked(r[by]) < _ranked(last)) is (way == "down") and r[by] != last]
        most = listed.k.get("most")
        return rows[:most] if most else rows

    def _holds(self, kind: Any, asked: Any, row: Mapping[str, Any], given: Mapping[str, Any]) -> bool:
        if isinstance(asked, words.Reading):
            sides: dict[str, Callable[[Any, Any], bool]] = {
                "<": lambda a, b: _ranked(a) < _ranked(b),
                "<=": lambda a, b: _ranked(a) <= _ranked(b),
                ">": lambda a, b: _ranked(a) > _ranked(b),
                ">=": lambda a, b: _ranked(a) >= _ranked(b),
                "is": lambda a, b: a == b,
                "and": lambda a, b: bool(a) and bool(b),
                "or": lambda a, b: bool(a) or bool(b),
            }
            if asked.name == "not":
                return not self._holds(kind, asked.of, row, given)
            if asked.name not in sides:
                raise Unsaid(f"a condition `{asked.name}` on the rows of {kind.__name__}")
            left, right = (self._side(kind, side, row, given) for side in (asked.of, asked.a[0]))
            return sides[asked.name](left, right)
        if callable(asked):
            names = asked.__code__.co_varnames[: asked.__code__.co_argcount]
            return bool(asked(**{name: given[name] if name in given else row.get(name) for name in names}))
        raise Unsaid(f"a choice of rows of {kind.__name__}")

    def _side(self, kind: Any, side: Any, row: Mapping[str, Any], given: Mapping[str, Any]) -> Any:
        if isinstance(side, words.Reading):
            return self._holds(kind, side, row, given)
        if isinstance(side, words.Keeps):
            return self.draws.own(row.get(name_of(kind.to, side)))
        if isinstance(side, words.Field):
            name = next((n for n, v in kind.takes.items() if v is side), None)
            if name is None:
                raise Unsaid(f"{kind.__name__}, whose condition reads a value it does not take")
            return given[name]
        return side

    def _told(self, kind: Any, rows: list[dict[str, Any]]) -> Reply:
        named = [name for name in kind.answers if name not in (None, EMPTY, TAKEN)]
        if len(named) != 1:
            raise Unsaid(f"{kind.__name__}, which has {len(named)} answers for a row that is there")
        cols = columns(kind.to)

        def one(row: Mapping[str, Any]) -> Reply:
            return Reply(named[0], values=row, fields=[(column.of[0], row.get(name)) for name, column in cols.items()])

        told = [one(row) for row in rows]
        out = one(rows[0]) if rows else Reply(named[0])
        out.rows = told
        for name, given in (kind.gives or {}).items() if isinstance(kind.gives, dict) else ():
            if name == "rows" or not rows:
                continue
            if isinstance(given, words.Keeps):
                out.values[name] = rows[0].get(name_of(kind.to, given))
            elif isinstance(given, tuple):
                out.values[name] = told
        return out


def usual(kind: Any) -> Any:
    """The answer a thing outside gives when nothing else is asked of it: the first one the move names."""
    return next((name for name in kind.answers if name is not None), None)


def _ranked(value: Any) -> Any:
    return "" if value is None else value


def blanks(place: Any) -> list[str]:
    where = place.at.of[1]
    return blank(where) if isinstance(where, str) else []


def path_of(place: Any, column: words.Keeps) -> str:
    return column.of[1] if len(column.of) > 1 else name_of(place, column)


def capture_of(said: Any) -> str | None:
    sure = said.sure if isinstance(said, words.refused) else said
    return sure.capture if isinstance(sure, words.seen) else None


def reason_of(said: words.refused, told: Any) -> str:
    found = at_path(told, said.reason) if isinstance(said.reason, str) and isinstance(told, dict) else None
    return str(found or said.otherwise or said.reason or "")


def body_of(file: Path) -> Any:
    text = file.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except ValueError:
        return text


def at_path(told: Any, path: str) -> Any:
    for name in path.split("."):
        if name == "*":
            raise Unsaid("a value of each item of an answer from outside")
        if isinstance(told, list) and name.isdigit() and int(name) < len(told):
            told = told[int(name)]
        elif isinstance(told, dict):
            told = told.get(name)
        else:
            return None
    return told
