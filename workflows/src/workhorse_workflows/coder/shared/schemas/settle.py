"""What a settle sweep found and did: the report lines, the conflicts for an agent and the lock."""
from __future__ import annotations

from pydantic import BaseModel

from workhorse_workflows.coder.shared.schemas._base import CoderResult


class Conflict(BaseModel):
    """One replay that stopped on files in one repository's worktree."""

    branch: str
    repo: str
    tree: str
    files: list[str]
    onto: str
    answer: str = ""


class SweepResult(CoderResult):
    """`sweep_deliveries` — one line per delivery, the conflicts left to an agent and the questions nobody answered, by key."""

    lines: dict[str, str] = {}
    order: list[str] = []
    conflicts: list[Conflict] = []
    gates: dict[str, str] = {}


class LockResult(CoderResult):
    """`take_lock` — whether this run holds the workspace's settle lock, and who does if not."""

    held: bool = False
    holder: str = ""


class SettleReport(CoderResult):
    """`write_report` — the report as written."""

    lines: dict[str, str] = {}
    order: list[str] = []
    path: str = ""


class SettleLoop(BaseModel):
    """What one pass of settle carries to the next: the lines so far, the conflicts to resolve, the branches left asked and the answers given."""

    lines: dict[str, str] = {}
    order: list[str] = []
    blocked: list[str] = []
    conflicts: list[Conflict] = []
    answers: dict[str, str] = {}


__all__ = ["Conflict", "LockResult", "SettleLoop", "SettleReport", "SweepResult"]
