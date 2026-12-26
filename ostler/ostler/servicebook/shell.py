"""One command run to its end, with what it printed."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass
class Ran:
    code: int
    out: str
    err: str


def run(command: Sequence[str], *, timeout: float = 120, text: str | None = None) -> Ran:
    done = subprocess.run(command, input=text, capture_output=True, text=True, errors="surrogateescape", timeout=timeout, check=False)
    return Ran(done.returncode, done.stdout, done.stderr)
