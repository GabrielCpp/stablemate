"""What a settle sweep found and did: the report lines, the conflicts for an agent and the lock."""
from __future__ import annotations

from pydantic import BaseModel

from workhorse_workflows.coder.role.result import CoderResult
from typing import Literal
from pydantic import Field
from workhorse.pyflow import dry_run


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


@dry_run(status="fixed")
class MergeFixResult(CoderResult):
    """`settle/prompts/resolve-replay.md`: the conflict resolution the replay turn wrote."""

    status: Literal["fixed", "failed", "blocked"] = Field(
        description="`fixed` — the branches merge cleanly now and the resolution is "
        "committed. `failed` — this attempt did not finish the resolution, but another one "
        "on the same two branches plausibly would. `blocked` — no attempt of this stage can "
        "resolve it: both sides of a conflict are deliberate and choosing between them is a "
        "product decision present in neither branch, the divergence is a history rewrite "
        "rather than a content conflict, or resolving it needs work in a repo you were not "
        "given. Resolving a conflict wrongly corrupts code silently rather than failing "
        "loudly, so hand it to an operator instead of guessing.",
    )
    notes: str = Field(
        default="",
        description="What you resolved — a content merge, or stale-duplicate remediation; "
        "say which. On `blocked`, exactly which files and which decision you could not make, "
        "and what you attempted first.",
    )


__all__ = ["Conflict", "LockResult", "SettleLoop", "SettleReport", "SweepResult", "MergeFixResult"]
