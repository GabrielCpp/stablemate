from __future__ import annotations

import json
from pathlib import Path
from typing import NamedTuple

OPTIONS_FILE = Path(__file__).parent / "assets" / "options.json"


class Option(NamedTuple):
    id: str
    label: str


class ClientOptions(NamedTuple):
    screens: tuple[Option, ...]
    tabs: tuple[Option, ...]
    actions: tuple[Option, ...]


def _read() -> ClientOptions:
    listed = json.loads(OPTIONS_FILE.read_bytes())
    return ClientOptions(*(tuple(Option(**one) for one in listed[group]) for group in ClientOptions._fields))


OPTIONS = _read()
