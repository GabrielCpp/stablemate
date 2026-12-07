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
    gate: str = ""


class CiTarget(BaseModel):
    """One pushed branch in one repository, whose CI is still to be seen."""

    branch: str
    repo: str


class SweepResult(CoderResult):
    """`sweep_deliveries` — one line per delivery, the conflicts left to an agent and the branches pushed."""

    lines: dict[str, str] = {}
    order: list[str] = []
    conflicts: list[Conflict] = []
    pushed: list[CiTarget] = []
    gates: list[str] = []


class LockResult(CoderResult):
    """`take_lock` — whether this run holds the workspace's settle lock, and who does if not."""

    held: bool = False
    holder: str = ""


class SettleReport(CoderResult):
    """`write_report` — the report as written, and the questions still open."""

    lines: dict[str, str] = {}
    order: list[str] = []
    gates: list[str] = []
    path: str = ""


class SettleLoop(BaseModel):
    """What one round of settle carries to the next: the lines so far, the conflicts to resolve and the branches left to an answer."""

    round: int = 0
    lines: dict[str, str] = {}
    order: list[str] = []
    gates: list[str] = []
    blocked: list[str] = []
    pushed: list[CiTarget] = []
    conflicts: list[Conflict] = []


class Asked(CoderResult):
    """`ask_conflict` — the gate that now holds the question, empty when none was written."""

    gate: str = ""


class CiSettled(CoderResult):
    """`clear_ci` — the branches whose CI flag was cleared."""

    cleared: list[str] = []


__all__ = ["Asked", "CiSettled", "CiTarget", "Conflict", "LockResult", "SettleLoop", "SettleReport", "SweepResult"]
