"""What the things outside the app answer: the captures of the book, with what the app changed there since."""
from __future__ import annotations

import copy
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from ostler import words
from ostler.layered.links import blank, many, root
from ostler.layered.play.draws import Unsaid

EACH = ".*."


def columns(place: Any) -> dict[str, words.Keeps]:
    return {name: value for name, value in vars(place).items() if isinstance(value, words.Keeps)}


def name_of(place: Any, kept: Any) -> str:
    return next(name for name, value in vars(place).items() if value is kept)


def path_of(place: Any, column: words.Keeps) -> str:
    return column.of[1] if len(column.of) > 1 else name_of(place, column)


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


class Companies:
    def __init__(self, book: Path) -> None:
        self.book = book
        self.changed: dict[tuple[Any, str], dict[str, Any]] = {}

    def change(self, move: words.Move) -> None:
        """What a move changed there. The next answer about the same thing shows it."""
        kind: Any = type(move)
        for column in many(getattr(kind, "changes", None)):
            said = next((name for name in vars(move) if name == name_of(kind.to, column)), None) if isinstance(
                column, words.Keeps) else None
            if said is not None:
                self.changed.setdefault((kind.to, address_of(move)), {})[path_of(kind.to, column)] = getattr(move, said)

    def answered(self, kind: Any, picked: Any, move: words.Move | None = None) -> tuple[Reply, str, str]:
        """One answer as its capture holds it, with the text the stand-in sends and the kind of that text."""
        said = kind.answers[picked]
        if isinstance(said, type(words.ours)):
            return Reply(picked), "", ""
        told, raw, form = self._captured(kind, said, picked)
        if move is not None:
            newer = self.changed.get((kind.to, address_of(move)), {})
            if newer and isinstance(told, dict):
                told = copy.deepcopy(told)
                raw = json.dumps(told) if [path for path, value in newer.items() if put(told, path, value)] else raw
        kept = columns(kind.to)
        fields = list(fields_of(kind.to, told))
        values = {name_of(kind.to, column): value for column, value in fields}
        if isinstance(kind.gives, dict):
            for name, value in kind.gives.items():
                if isinstance(value, type):
                    values[name] = told if value is not str or isinstance(told, str) else json.dumps(told)
                elif isinstance(value, words.Keeps):
                    values.setdefault(name, values.get(name_of(kind.to, value)))
        refused = isinstance(said, words.refused)
        reached = [(column.of[0], value) for column, value in fields if column in kept.values()]
        return Reply(picked, refused=refused, values=values, fields=reached, reason=reason_of(said, told) if refused else ""), raw, form

    def _captured(self, kind: Any, said: Any, picked: Any) -> tuple[Any, str, str]:
        sure = said.sure if isinstance(said, words.refused) else said
        if not isinstance(sure, words.seen) or sure.capture is None:
            raise Unsaid(f"{kind.__name__} answered {picked!r}, which holds no capture")
        file = self.book / sure.capture
        if not file.is_file():
            raise Unsaid(f"{sure.capture}, which the book does not hold")
        raw = file.read_text(encoding="utf-8")
        form = "application/json" if file.suffix == ".json" else "text/plain"
        try:
            return json.loads(raw), raw, form
        except ValueError:
            return raw, raw, form


def fields_of(place: Any, told: Any) -> Iterable[tuple[words.Keeps, Any]]:
    """Each column with its value. What stands inside each item of a list belongs to the rows of that list."""
    kept = columns(place)
    paths = {column: path_of(place, column) for column in kept.values()}
    for column, path in paths.items():
        if EACH in path:
            continue
        inner = {one: below.removeprefix(path + EACH) for one, below in paths.items() if below.startswith(path + EACH)}
        value = at_path(told, path)
        if inner and isinstance(value, list):
            value = [Reply(values={name_of(place, one): at_path(item, below) for one, below in inner.items()},
                           fields=[(one.of[0], at_path(item, below)) for one, below in inner.items()]) for item in value]
        yield column, value


def address_of(move: words.Move) -> str:
    takes = type(move).takes
    path = str(takes.get("path", "")) if isinstance(takes, dict) else ""
    for name in blank(path):
        path = path.replace("{" + name + "}", str(getattr(move, name, "")))
    return path


def reason_of(said: words.refused, told: Any) -> str:
    found = at_path(told, said.reason) if isinstance(said.reason, str) and isinstance(told, dict) else None
    return str(found or said.otherwise or said.reason or "")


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


def put(told: Any, path: str, value: Any) -> bool:
    """Sets what stands at a path. An answer without that place stays as it is."""
    *above, last = path.split(".")
    inside = at_path(told, ".".join(above)) if above else told
    if not isinstance(inside, dict) or last not in inside:
        return False
    inside[last] = value
    return True
