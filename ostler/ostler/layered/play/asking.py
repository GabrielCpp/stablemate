"""What a caller sends to an entry, and what the entry makes of it before its core runs."""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from ostler import words
from ostler.layered.links import root
from ostler.layered.play.draws import Unsaid

TYPED = ("path", "query", "header", "cookie", "argument", "environment")
WHOLE = "*"
YES = {"true": True, "false": False}


class Left:
    """An input the caller leaves out."""

    def __repr__(self) -> str:
        return "left out"


LEFT_OUT = Left()


@dataclass
class Request:
    """A call as it goes out."""

    method: str
    path: str
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes | None = None


@dataclass
class Asked:
    """One use of an entry: what is sent for each input, and what makes it worth trying."""

    entry: Any
    sends: dict[str, Any]
    why: str
    other: str = ""
    person: dict[str, Any] = field(default_factory=dict)
    told: dict[Any, Any] = field(default_factory=dict)
    sent: Any = None
    """Changes the request, or the command line, just before it goes out."""
    ends: Any = None
    """The Result the way it is read ends in, before its values are looked at."""
    instead: Any = None
    """The entry that answers in place of the one named."""
    gives: tuple[Any, ...] = ()
    given: dict[str, Any] = field(default_factory=dict)
    adds: tuple[Any, ...] = ()
    gated: bool = False
    before_gate: bool = False


def place_name(name: str, taken: words.From) -> str:
    return taken.k.get("name", name)


def nested(flat: Mapping[str, Any]) -> dict[str, Any]:
    """The names with dots as objects inside objects."""
    out: dict[str, Any] = {}
    for name, value in flat.items():
        *above, last = name.split(".")
        inner = out
        for each in above:
            inner = inner.setdefault(each, {})
        inner[last] = value
    return out


def named_in_body(sources: Mapping[str, words.From]) -> dict[str, str]:
    """Each input that is one name of the body, with that name."""
    return {name: place_name(name, source) for name, source in sources.items()
            if source.of[0] == "body" and place_name(name, source) != WHOLE}


def whole(sends: dict[str, Any], sources: Mapping[str, words.From]) -> dict[str, Any]:
    """What is sent, with the text of the whole body for an entry that takes that text and names in it too."""
    named = named_in_body(sources)
    raw = [name for name, source in sources.items() if source.of[0] == "body" and name not in named]
    if not raw or not named or sends.get(raw[0], LEFT_OUT) is not LEFT_OUT:
        return sends
    flat = {place: sends[name] for name, place in named.items() if sends.get(name, LEFT_OUT) is not LEFT_OUT}
    if not flat:
        return sends
    text = json.dumps(nested(flat))
    return {**sends, raw[0]: text if typed(sources[raw[0]].k.get("of"), text) else text.encode()}


def typed(asked: Any, value: Any) -> bool:
    """Whether a value has the type of the field, its limits left aside."""
    wanted = root(asked) if isinstance(asked, words.Field) else asked
    kind = wanted.of[0] if isinstance(wanted, words.Field) and wanted.of else str
    if value is None:
        return False
    if isinstance(kind, str):
        return isinstance(value, str)
    if isinstance(kind, list):
        return isinstance(value, list)
    if kind in (int, float):
        return isinstance(value, (int, float) if kind is float else int) and not isinstance(value, bool)
    return isinstance(value, kind)


def fits(asked: Any, value: Any) -> bool:
    """Whether a value is one the field can hold."""
    wanted = root(asked) if isinstance(asked, words.Field) else asked
    if not isinstance(wanted, words.Field):
        return True
    if value is None:
        return bool(asked.k.get("optional") or wanted.k.get("optional"))
    facts = {**wanted.k, **asked.k}
    kind = wanted.of[0] if wanted.of else str
    if isinstance(kind, str):
        return value in wanted.of
    if isinstance(kind, list):
        if not isinstance(value, (list, tuple)):
            return False
        most = facts.get("longest", facts.get("most"))
        if len(value) < facts.get("least", 0):
            return False
        return most is None or len(value) <= most
    if kind is float and isinstance(value, int) and not isinstance(value, bool):
        value = float(value)
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        return False
    size = len(value) if isinstance(value, (str, bytes)) else value
    if isinstance(size, (int, float)):
        most = facts.get("longest", facts.get("most"))
        if size < facts.get("least", size) or (most is not None and size > most):
            return False
    shape = facts.get("shape")
    return not (isinstance(value, str) and shape and "drawn" not in facts and not re.fullmatch(shape, value))


def _list_field(asked: Any) -> bool:
    wanted = root(asked) if isinstance(asked, words.Field) else asked
    kind = wanted.of[0] if isinstance(wanted, words.Field) and wanted.of else str
    return isinstance(kind, list)


def read(asked: Any, came: Any, place: str) -> Any:
    """A value as its field types it. Everything on an address or a command line comes as text."""
    wanted = root(asked) if isinstance(asked, words.Field) else asked
    kind = wanted.of[0] if isinstance(wanted, words.Field) and wanted.of else wanted if isinstance(wanted, type) else str
    if place not in TYPED:
        return came
    if isinstance(kind, list):
        elem = kind[0] if kind else str
        if isinstance(came, (list, tuple)):
            return [read(elem, item, place) for item in came]
        if isinstance(came, str):
            return [read(elem, came, place)]
        return came
    if not isinstance(came, str) or kind in (str, bytes) or isinstance(kind, str):
        return came
    try:
        return YES[came.lower()] if kind is bool else kind(came) if kind in (int, float) else came
    except (KeyError, ValueError):
        return came


def taken_in(takes: dict[str, Any], sends: dict[str, Any]) -> tuple[dict[str, Any], type | None]:
    """The inputs the core gets, or the Result the entry ends in without it."""
    given: dict[str, Any] = {}
    for name, source in takes.items():
        if not isinstance(source, words.From):
            given[name] = source
            continue
        place, asked = source.of[0], source.k.get("of")
        wrong = source.k.get("wrong")
        came = sends.get(name, LEFT_OUT)
        if came is LEFT_OUT:
            if "starts" in source.k:
                given[name] = source.k["starts"]
                continue
            missing = source.k.get("missing", wrong)
            if missing is None:
                raise Unsaid(f"what happens when {place_name(name, source)} is left out")
            return given, missing
        value = read(asked, came, place)
        check = source.k.get("check")
        rejected = False
        if check is not None:
            if place in TYPED and _list_field(asked):
                items = came if isinstance(came, (list, tuple)) else [came]
                checked = [check(str(item)) for item in items]
                value = None if any(item is None for item in checked) else checked
            else:
                value = check(str(came)) if place in TYPED else check(value) if typed(asked, value) else None
            rejected = came is not None and value is None
        if rejected or not fits(asked, value):
            if wrong is not None:
                return {**given, name: came}, wrong
            if place != "path" or value is None:
                raise Unsaid(f"what happens when {place_name(name, source)} does not fit its field")
        given[name] = value
    return given, None
