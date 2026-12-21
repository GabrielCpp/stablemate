"""What a page shows a person, read from the browser's own account of it."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import yaml

ITEM = re.compile(r'^(?P<role>[a-z]+)(?: (?P<name>"(?:[^"\\]|\\.)*"))?')


@dataclass
class Seen:
    role: str
    name: str
    inside: list[Seen] = field(default_factory=list)
    value: str = ""

    def all(self) -> Iterator[Seen]:
        yield self
        for each in self.inside:
            yield from each.all()


class Sight:
    """The page as a scenario reads it: its rows by column, its controls by role and name, its words."""

    def __init__(self, items: Sequence[Seen]) -> None:
        self.items = tuple(items)

    @property
    def rows(self) -> list[dict[str, str]]:
        found: list[dict[str, str]] = []
        for table in (each for each in self.items if each.role in ("table", "grid", "treegrid")):
            inside = list(table.all())
            heads = [each.name for each in inside if each.role == "columnheader"]
            for row in (each for each in inside if each.role == "row"):
                cells = [each.name for each in row.inside if each.role in ("cell", "gridcell", "rowheader")]
                if cells:
                    found.append({head: cell for head, cell in zip(heads, cells, strict=False)})
        return found

    def has(self, role: str, name: str = "") -> bool:
        return any(each.role == role and (not name or each.name == name) for each in self.items)

    def value(self, role: str, name: str) -> str | None:
        """What a field holds now, or None when the page has no such field."""
        return next((each.value for each in self.items if each.role == role and each.name == name), None)

    @property
    def text(self) -> str:
        return "\n".join(dict.fromkeys(told for each in self.items for told in (each.name, each.value) if told))

    def __str__(self) -> str:
        return self.text


def read_snapshot(text: str) -> list[Seen]:
    return list(_seen(yaml.safe_load(text) or []))


def _seen(items: Any) -> Iterator[Seen]:
    for item in items if isinstance(items, list) else [items]:
        if isinstance(item, Mapping):
            for key, inside in item.items():
                told = _one(str(key))
                if told is None:
                    continue
                if isinstance(inside, list):
                    told.inside = list(_seen(inside))
                else:
                    told.value = str(inside)
                    told.name = told.name or told.value
                yield told
        else:
            told = _one(str(item))
            if told is not None:
                yield told


def _one(text: str) -> Seen | None:
    found = ITEM.match(text)
    return Seen(found["role"], json.loads(found["name"]) if found["name"] else "") if found else None
