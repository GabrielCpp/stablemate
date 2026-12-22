"""The files of a stack that leave blanks for what a copy of it knows: its folder, its addresses, its checkouts."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from jinja2 import Environment, StrictUndefined, UndefinedError


class StackError(Exception):
    """The stack cannot run, and the message says which part and why."""


class Told(dict[str, str]):
    """The outputs so far. A name not given yet reads as empty, because its template is rendered again later."""

    def __missing__(self, name: str) -> str:
        return ""


def filled(file: Path, values: Mapping[str, Any], repository: str) -> str:
    engine = Environment(undefined=StrictUndefined, keep_trailing_newline=True, autoescape=False)
    try:
        return engine.from_string(file.read_text(encoding="utf-8")).render(values)
    except UndefinedError as missing:
        found = ", ".join(sorted(values["repos"])) or "none"
        raise StackError(f"{file}: {missing}. The stack of {repository} names a checkout as `repo` or in `repos`, which the "
                         f"stablemate config lists under [workspaces]. Checkouts found: {found}") from missing
