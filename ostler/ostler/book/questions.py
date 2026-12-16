"""The whys nothing written settles, one line each in `QUESTIONS.md` beside `service.py` or beside the feature it is about."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from ostler.book import decisions

ENTRY = re.compile(r"^- (\w+): (.+)$")
NEAR = re.compile(r"^(?:[-*+]\s*)?\w+\s*:\s*\S")


@dataclass(frozen=True)
class Question:
    element: str
    text: str
    line: int
    path: str


def rows(module: str) -> list[tuple[str, int, str]]:
    found: list[tuple[str, int, str]] = []
    for place in decisions.folders(module):
        path = os.path.join(place, "QUESTIONS.md")
        if os.path.isfile(path):
            with open(path) as f:
                found += [(path, n, row.strip()) for n, row in enumerate(f.read().splitlines(), 1)]
    return found


def load(module: str) -> list[Question]:
    found = [(path, n, ENTRY.match(row)) for path, n, row in rows(module)]
    return [Question(m.group(1), m.group(2).strip(), n, path) for path, n, m in found if m]


def unread(module: str) -> list[tuple[str, int]]:
    """The file and number of each line shaped like an entry that `load` does not read as one."""
    return [(path, n) for path, n, row in rows(module) if NEAR.match(row) and not ENTRY.match(row)]
