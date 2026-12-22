"""The name a part goes by, which may leave a blank for what differs from one page to the next."""

from __future__ import annotations

import re
from collections.abc import Mapping
from functools import cache
from typing import Any

BLANK = re.compile(r"\{(?P<name>\w+)(?::(?P<kind>\w*))?\}")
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


def goes_by(called: str, name: str) -> bool:
    shape, read = pattern(called), " ".join(name.split())
    return read == " ".join(called.split()) if shape is None else shape.search(read) is not None
