"""The values a play sends, and how an answer is held against the shape the book gives it."""

from __future__ import annotations

import json
import re
import secrets
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any

from ostler.servicebook import supplied, words
from ostler.servicebook.states import MISSING

if TYPE_CHECKING:
    from ostler.servicebook.seen import Sight

PLACE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
BLANK = re.compile(r"<([^<>]+)>")


class Mismatch(Exception):
    def __init__(self, book: str, service: str, *, kind: str = "Wrong") -> None:
        super().__init__(f"{book} / {service}")
        self.book, self.service, self.kind = book, service, kind


class Asked:
    """What a request carries, by name. A field left out reads as None."""

    def __init__(self, actor: Any, sent: Mapping[str, Any], flags: Mapping[str, bool] | None = None) -> None:
        self.actor, self.now, self.flags = actor, datetime.now().astimezone(), dict(flags or {})
        self.__dict__.update(sent)


class View:
    """An answer as a journey reads it: its fields by name, its lines in order."""

    def __init__(self, code: int | str | None, text: str, values: Mapping[str, Any] | None = None,
                 learned: Mapping[tuple[type, str], Any] | None = None) -> None:
        self.code, self.text, self.made, self.learned = code, text, [], learned or {}
        self.made: list[words.Record]
        self.met: Mapping[tuple[str, str], frozenset[str]] = {}
        self.cells: Mapping[str, Any] = {}
        self.seen: Sight | None = None
        self.passed: tuple[type[words.Screen], ...] = ()
        self.__dict__.update(values or {})

    def __iter__(self) -> Iterator[str]:
        return iter(self.text.splitlines())

    def __getattr__(self, name: str) -> Any:
        raise AttributeError(f"the answer holds no {name}: {short(self.text)}", name=name, obj=self)


@dataclass
class Fit:
    """What one comparison may use, and what it found out."""

    asked: Asked
    shown: Callable[[Any], bool]
    strict: bool = True
    learned: dict[tuple[type, str], Any] = field(default_factory=dict)


def short(value: Any, most: int = 160) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    text = " ".join(text.split())
    return text if len(text) <= most else f"{text[:most]}…"


def sample(name: str, field: words.Field) -> Any:
    if field.example is not None:
        return supplied.renewed(field.example)
    if field.one_of:
        return None if field.one_of[0] == MISSING else field.one_of[0]
    if field.type is bytes:
        least = max(1, int(field.least or 1))
        return b"x" * least
    if field.type is dict:
        return {"sample": name}
    if field.type in (int, float):
        return field.type(field.least if field.least is not None else field.most or 1)
    if field.type is bool:
        return True
    if field.type is datetime:
        return datetime.now().astimezone().isoformat()
    text = f"{name}-{secrets.token_hex(4)}"
    least = int(field.least or 0)
    return (text + "x" * max(0, least - len(text)))[: int(field.most) if field.most else None]


def fill(template: str, values: Mapping[str, Any]) -> str:
    return PLACE.sub(lambda found: str(values[found[1]]) if values.get(found[1]) is not None else found[0], template)


def read_text(template: str, text: str) -> dict[str, str] | None:
    """The values a text gives to the places of a template, or None when the text holds no such line."""
    pieces = PLACE.split(template)
    pattern = "".join(
        re.escape(piece) if at % 2 == 0 else f"(?P<{piece}>.+?)" for at, piece in enumerate(pieces)
    )
    found = re.search(pattern + (r"(?=\s*$)" if pieces[-1] == "" else ""), text, re.MULTILINE)
    return found.groupdict() if found else None


def of_type(field: words.Field, value: Any) -> Any:
    if field.type is datetime:
        try:
            return datetime.fromisoformat(value)
        except (TypeError, ValueError):
            raise Mismatch(f"{field.name} is a time", f"gave {short(value)}") from None
    kinds = {float: (int, float), int: int, str: str, bool: bool, dict: dict, bytes: bytes}
    wanted = kinds.get(field.type, object)
    if not isinstance(value, wanted) or (field.type is int and isinstance(value, bool)):
        raise Mismatch(f"{field.name or 'the value'} is a {field.type.__name__}", f"gave {short(value)}")
    size = len(value) if isinstance(value, (str, dict, bytes)) else value
    if isinstance(size, (int, float)) and (
        (field.least is not None and size < field.least) or (field.most is not None and size > field.most)
    ):
        raise Mismatch(f"{field.name} stays from {field.least} to {field.most}", f"gave {short(value)}")
    if field.one_of and value not in field.one_of:
        raise Mismatch(f"{field.name} is one of {', '.join(map(str, field.one_of))}", f"gave {short(value)}")
    return value


def fit(shape: Any, value: Any, use: Fit, when: Mapping[str, Any], path: str = "") -> Any:
    """Holds a value against a shape and gives it back in the book's own types."""
    if isinstance(shape, type) and issubclass(shape, words.Record):
        told = fit_fields(shape.fields(), value, use, when, path)
        return shape(**told)
    if value is None and isinstance(shape, (words.Field, words.Listed)) and shape.null:
        return [] if isinstance(shape, words.Listed) else None
    if isinstance(shape, words.Listed):
        return fit_list(shape, value, use, when, path)
    if isinstance(shape, words.Field):
        nested = isinstance(shape.type, type) and issubclass(shape.type, words.Record)
        told = fit(shape.type, value, use, when, path) if nested else of_type(shape, value)
        if shape.owner:
            use.learned.setdefault((shape.owner, shape.name), told)
        return told
    if isinstance(shape, Mapping):
        keyed = any(isinstance(key, words.Field) for key in shape)
        return (fit_keyed if keyed else fit_fields)(shape, value, use, when, path)
    if isinstance(shape, str) and BLANK.search(shape):
        return value
    if ([*shape] if isinstance(shape, tuple) else shape) != value:
        raise Mismatch(f"gives {short(shape)}", f"gave {short(value)}")
    return value


def fit_fields(shape: Mapping[str, Any], value: Any, use: Fit, when: Mapping[str, Any], path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise Mismatch(f"answers with {', '.join(shape)}", f"answered {short(value)}")
    told, named = {}, {fill(name, use.asked.__dict__): name for name in shape}
    for name, written in named.items():
        place = f"{path}{written}"
        condition = when.get(place)
        due = use.shown(condition) if condition is not None else name in value or getattr(shape[written], "required", True)
        if not due and name in value:
            raise Mismatch(f"leaves {place} out here", f"gave {short(value[name])}")
        if due and name not in value:
            raise Mismatch(f"gives {place}", f"answered {short(value)}")
        if due:
            told[name] = fit(shape[written], value[name], use, when, f"{place}.")
    extra = sorted(value.keys() - named.keys())
    if extra and use.strict:
        raise Mismatch(f"names no {path}{extra[0]}", f"gave {short(value[extra[0]])}", kind="Missing")
    return told


def fit_keyed(shape: Mapping[Any, Any], value: Any, use: Fit, when: Mapping[str, Any], path: str) -> dict[str, Any]:
    """An object the service keys by a field: every key fits the field, and every entry the shape under it."""
    [(key, entry)] = shape.items()
    named = key.name or "key"
    if not isinstance(value, dict):
        raise Mismatch(f"answers with an object keyed by {named}", f"answered {short(value)}")
    learned, use.learned = use.learned, {}
    told = {of_type(key, name): fit(entry, each, use, when, f"{path}<{named}>.") for name, each in value.items()}
    use.learned = learned
    return told


def fit_list(shape: words.Listed, value: Any, use: Fit, when: Mapping[str, Any], path: str) -> list[Any]:
    if not isinstance(value, list):
        raise Mismatch("answers with a list", f"answered {short(value)}")
    if shape.least is not None and len(value) < shape.least:
        raise Mismatch(f"lists at least {shape.least}", f"listed {len(value)}")
    if shape.most is not None and len(value) > shape.most:
        raise Mismatch(f"lists at most {shape.most}", f"listed {len(value)}")
    learned = use.learned
    use.learned = {}
    told = [fit(shape.of, each, use, when, path) for each in value]
    use.learned = learned
    if shape.order:
        order = [getattr(each, shape.order) if isinstance(each, words.Record) else each[shape.order] for each in told]
        if order != sorted(order, reverse=shape.newest_first):
            raise Mismatch(f"lists by {shape.order}, {'newest' if shape.newest_first else 'oldest'} first",
                           f"listed {short([str(each) for each in order])}")
    return told


DURATIONS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}


def seconds(text: str) -> float:
    count, unit = text.split()
    return float(count) * DURATIONS[unit.rstrip("s")]
