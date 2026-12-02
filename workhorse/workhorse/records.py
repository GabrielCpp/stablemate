"""The records a run writes to disk and reads back."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

NodePhase = Literal["enter", "done", "terminal", "error", "interrupted", "rewind"]


class PyflowCheckpoint(BaseModel):
    """The state a Python state machine resumes from."""

    engine: Literal["pyflow"] = "pyflow"
    workflow: str = ""
    run_id: str = ""
    flow: str | None = None
    state: str = Field(min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)
    waiting_on: str | None = None
    inputs: dict[str, Any] = Field(default_factory=dict)
    ctx: Any = None
    seq: int = 0
    updated_at: str = ""


class NodeGraphCheckpoint(BaseModel):
    """A checkpoint from the retired YAML engine: a node id plus the ambient bag."""

    engine: str | None = None
    workflow: str = ""
    run_id: str = ""
    current_id: str = Field(min_length=1)
    context: dict[str, Any] = Field(default_factory=dict)
    seq: int = 0
    updated_at: str = ""


Checkpoint = PyflowCheckpoint | NodeGraphCheckpoint

_CHECKPOINT = TypeAdapter(Checkpoint)


def parse_checkpoint(text: str) -> Checkpoint:
    """Parse a `checkpoint.json` body."""
    return _CHECKPOINT.validate_json(text)


class RepoObservation(BaseModel):
    """What git said about a working tree at one moment."""

    path: str = ""
    root: str = ""
    origin: str = ""
    head: str = ""
    branch: str = ""
    dirty: bool | None = None


class WorktreeOutcome(BaseModel):
    """What the end of a run did with the worktree `--worktree` cut for it."""

    action: Literal["removed", "kept"]
    reason: str = ""
    branch_deleted: bool = False


class BookLanding(BaseModel):
    """What landing a run's book branch on the artifacts base did."""

    action: Literal["nothing", "landed", "rebased", "conflict", "kept"]
    reason: str = ""
    files: list[str] = Field(default_factory=list)


class RunWorktree(BaseModel):
    """One linked worktree `--worktree` cut for a run, in one repository of its workspace."""

    name: str = ""
    path: str = ""
    branch: str = ""
    repo: str = ""
    base: str = ""
    books: bool = False
    landing: BookLanding | None = None
    outcome: WorktreeOutcome | None = None


class RunRecord(BaseModel):
    """`run.json` — what a run directory says about itself between processes."""

    workflow: str = ""
    run_id: str = ""
    started_at: str = ""
    ended_at: str | None = None
    terminal: str | None = None
    interrupted_at: str | None = None
    error: str | None = None
    previous_process_died_at: str | None = None
    previous_process_pid: int | None = None
    pid: int | None = None
    repo_start: RepoObservation | None = None
    repo_end: RepoObservation | None = None
    profile: str = ""
    profile_config: dict[str, Any] = Field(default_factory=dict)
    worktree_path: str = ""
    worktree_branch: str = ""
    worktree_repo: str = ""
    worktree_base: str = ""
    worktree_outcome: WorktreeOutcome | None = None
    worktrees: list[RunWorktree] = Field(default_factory=list)
    cap_waited_s: float = 0.0
    operator_waited_s: float = 0.0


def run_worktrees(record: RunRecord) -> list[RunWorktree]:
    """The run's worktrees: the list, or the one an older record stored in its flat fields."""
    if record.worktrees or not record.worktree_path:
        return list(record.worktrees)
    return [
        RunWorktree(
            name=Path(record.worktree_repo or record.worktree_path).name,
            path=record.worktree_path,
            branch=record.worktree_branch,
            repo=record.worktree_repo,
            base=record.worktree_base,
            outcome=record.worktree_outcome,
        )
    ]


class LaunchRecord(BaseModel):
    """`launch.json` — what started *this process*, for whoever outlives it."""

    argv: list[str] = Field(default_factory=list)
    resume_argv: list[str] = Field(default_factory=list)
    cwd: str = ""
    program: str = ""
    pid: int | None = None
    started_at: str = ""
    resume_generation: int = 0
    container: bool = False


class TreeStart(BaseModel):
    """One directory's working tree as a turn found it, untracked files included."""

    path: str = ""
    head: str = ""
    tree: str = ""


def parse_launch_record(text: str) -> LaunchRecord:
    """Parse a `launch.json` body."""
    return LaunchRecord.model_validate_json(text)


def parse_run_record(text: str) -> RunRecord:
    """Parse a `run.json` body."""
    return RunRecord.model_validate_json(text)


class NodeEvent(BaseModel):
    """One line of `events.jsonl`."""

    model_config = ConfigDict(extra="allow")

    ts: str
    seq: int
    node: str
    phase: NodePhase


__all__ = [
    "Checkpoint",
    "NodeEvent",
    "NodeGraphCheckpoint",
    "NodePhase",
    "PyflowCheckpoint",
    "RunRecord",
    "TreeStart",
    "WorktreeOutcome",
    "parse_checkpoint",
    "parse_run_record",
]
