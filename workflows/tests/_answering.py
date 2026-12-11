"""The person a parked run waits on: reads each gate and answers it."""
from __future__ import annotations

from pathlib import Path
from typing import Any


class Operator:
    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.gates: list[str] = []

    def __call__(self, path: Path, **kwargs: Any) -> None:
        self.gates.append(path.read_text(encoding="utf-8"))
        path.write_text(f"STATUS: ANSWERED\n\n{self.answer}\n", encoding="utf-8")
