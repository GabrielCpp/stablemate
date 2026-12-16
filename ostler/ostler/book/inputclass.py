"""One class of input the run tries on a call, and the class a command's own parser refuses."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ostler.book.outcome import Refusals

ARGV = "argv"
UNKNOWN_FLAG = "--a-flag-no-command-has"


@dataclass(frozen=True)
class InputClass:
    place: str
    name: str
    kind: str
    value: Any
    valid: bool
    default: str = ""
    edits: tuple[tuple[str, Any], ...] = ()

    @property
    def label(self) -> str:
        return f"{self.name} {self.kind}"


def flag_classes(refusals: Refusals) -> list[InputClass]:
    """The flag no command has, where the command says how it refuses one."""
    if refusals.unknown_flag is None:
        return []
    return [InputClass(ARGV, "flag", "unknown", UNKNOWN_FLAG, False, "unknown_flag")]
