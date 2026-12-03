"""`QaOutcome` — the shared return shape for every `ostler qa` subcommand."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


TAIL_LINES = 10


def tail_lines(text: str | None, count: int = TAIL_LINES) -> str:
    """The last *count* non-empty lines of *text*."""
    return "\n".join([line for line in (text or "").splitlines() if line.strip()][-count:])


@dataclass(frozen=True)
class StepFailure:
    """The step of a stack bring-up that failed: its kind (compose, phone or device step), its name, the tail of its stderr and the copy the run leased."""

    kind: str
    name: str
    stderr_tail: str
    copy: str

    def text(self) -> str:
        head = f"{self.kind} `{self.name}` failed on copy {self.copy}"
        return f"{head}:\n{self.stderr_tail}" if self.stderr_tail else head


@dataclass
class QaOutcome:
    ok: bool
    message: str
    data: dict[str, Any] = field(default_factory=dict)
    status: str = ""

    def __post_init__(self) -> None:
        if not self.status:
            self.status = "passed" if self.ok else "failed"
        self.data.setdefault("status", self.status)
