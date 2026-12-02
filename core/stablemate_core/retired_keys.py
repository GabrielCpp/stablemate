"""Config keys that no tool reads any more, found by line so a refusal can name it."""

from __future__ import annotations

import re

RETIRED_KEYS = ("timeout_scale", "review_minutes")

_RETIRED_KEY_LINE = re.compile(rf"(?<![\w-])({'|'.join(RETIRED_KEYS)})\s*=")


class RetiredKeyError(ValueError):
    """A config line sets a key no tool reads any more."""


def checked(text: str, *, strict: bool) -> str:
    """``text`` unchanged, or with ``strict`` a :class:`RetiredKeyError` naming the first line that sets a retired key."""
    if not strict:
        return text
    for number, line in enumerate(text.splitlines(), start=1):
        found = None if line.lstrip().startswith("#") else _RETIRED_KEY_LINE.search(line)
        if found:
            raise RetiredKeyError(
                f"line {number} sets `{found.group(1)}`, which no tool reads any more. "
                "Every agent turn now has one flat 3 h limit. Delete that line."
            )
    return text
