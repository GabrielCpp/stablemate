"""The name a part goes by, which may leave a blank for what differs from one page to the next."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from functools import cache
from typing import Any

BLANK = re.compile(r"\{(?P<name>\w+)(?::(?P<kind>\w*))?\}")
EMAIL = "{actor.email}"
KINDS = {"text": r"\S(?:.*\S)?", "number": r"[-+]?\d(?:[\d.,'\u00a0\u202f ]*\d)?"}


def unknown_blanks(called: str) -> list[str]:
    return [found[0] for found in BLANK.finditer(called) if (found["kind"] or "text") not in KINDS]


def filled(called: str, values: Mapping[str, Any]) -> str:
    """The name with each blank a step gives a value for written in."""
    return BLANK.sub(lambda found: str(values[found["name"]]) if found["name"] in values else found[0], called)


@cache
def pattern(called: str) -> re.Pattern[str] | None:
    """What every name with these blanks filled reads like, or None for a name that leaves none."""
    text, at, made = " ".join(called.split()), 0, ""
    for found in BLANK.finditer(text):
        kind = KINDS.get(found["kind"] or "text")
        if kind is not None:
            made += re.escape(text[at:found.start()]) + kind
            at = found.end()
    return re.compile(f"^{made}{re.escape(text[at:])}$") if at else None


def closest(name: str, among: Iterable[str]) -> str | None:
    """Of the names a book gives that fit this one, the one with the most fixed text: `Sign in` before `{article} {topic}`."""
    return max((each for each in among if goes_by(each, name)), key=fixed, default=None)


def fixed(called: str) -> int:
    """How many characters of a name no blank stands for."""
    return len(BLANK.sub("", called))


def goes_by(called: str, name: str) -> bool:
    shape, read = pattern(called), " ".join(name.split())
    return read == " ".join(called.split()) if shape is None else shape.search(read) is not None


def within(called: str, text: str) -> bool:
    """Whether these words stand anywhere in a longer text, however its lines break."""
    shape, read = pattern(called), " ".join(text.split())
    return " ".join(called.split()) in read if shape is None else re.search(shape.pattern[1:-1], read) is not None


def field_said(self: Any) -> str:
    return f"{self.owner.__name__}.{self.name}" if self.owner else f"a {getattr(self.type, '__name__', self.type)}"


def part_said(self: Any) -> str:
    return f'{self.role} "{self.called}"' if self.called else self.role
