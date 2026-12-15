"""Config keys that no tool reads any more, found by line so a refusal can name it."""

from __future__ import annotations

import re

_FLAT_TURN_LIMIT = "Every agent turn now has one flat 3 h limit."

RETIRED_KEYS = {
    "timeout_scale": _FLAT_TURN_LIMIT,
    "review_minutes": _FLAT_TURN_LIMIT,
    "compact_window": "A claude turn now compacts at the autoCompactWindow of the operator's Claude settings.",
}

RETIRED_DISPATCH_KEYS = ("command", "worktree", "params")

_RETIRED_KEY_LINE = re.compile(rf"(?<![\w-])({'|'.join(RETIRED_KEYS)})\s*=")
_TABLE_HEADER = re.compile(r"^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*(?:#.*)?$")
_DISPATCH_KEY_LINE = re.compile(rf"^\s*({'|'.join(RETIRED_DISPATCH_KEYS)})\s*=")
_DISPATCH_TABLE = "groom.dispatch."


class RetiredKeyError(ValueError):
    """A config line sets a key no tool reads any more."""


def _dispatch_key(line: str, table: str) -> str | None:
    """The retired key that ``line`` sets or opens under a ``[groom.dispatch.NAME]`` table, if any."""
    header = _TABLE_HEADER.match(line)
    if header is not None:
        name = header.group(1)
        last = name.rsplit(".", 1)[-1]
        in_dispatch = name.startswith(_DISPATCH_TABLE) and name.count(".") > _DISPATCH_TABLE.count(".")
        return last if in_dispatch and last in RETIRED_DISPATCH_KEYS else None
    if not table.startswith(_DISPATCH_TABLE):
        return None
    found = _DISPATCH_KEY_LINE.match(line)
    return found.group(1) if found else None


def _current_table(line: str, table: str) -> str:
    header = _TABLE_HEADER.match(line)
    return header.group(1) if header is not None else table


def checked(text: str, *, strict: bool) -> str:
    """``text`` unchanged, or with ``strict`` a :class:`RetiredKeyError` naming the first line that sets a retired key."""
    if not strict:
        return text
    table = ""
    for number, line in enumerate(text.splitlines(), start=1):
        if line.lstrip().startswith("#"):
            continue
        dispatch_key = _dispatch_key(line, table)
        if dispatch_key:
            raise RetiredKeyError(
                f"line {number} sets `{dispatch_key}` under a `groom.dispatch` table, "
                "which no tool reads any more. A queue is each installed workflow, and "
                "only `concurrency` is read. Delete that line."
            )
        table = _current_table(line, table)
        found = _RETIRED_KEY_LINE.search(line)
        if found:
            raise RetiredKeyError(
                f"line {number} sets `{found.group(1)}`, which no tool reads any more. "
                f"{RETIRED_KEYS[found.group(1)]} Delete that line."
            )
    return text
