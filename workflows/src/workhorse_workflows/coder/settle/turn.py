"""The one agent turn that resolves a replay stopped on conflicts, for every flow that replays a branch."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from workhorse_workflows.coder.role.turn_limit import SILENCE_S, owner_profile, turn_seconds
from workhorse_workflows.coder.settle.value import Conflict, MergeFixResult
from workhorse_workflows.kit.schema import schema_block


def conflict_turn(conflict: Conflict, turn_minutes: int, dirs: Sequence[str]) -> dict[str, Any]:
    """The limits and the working directory of the turn on *conflict*."""
    limit = turn_seconds(turn_minutes)
    return {
        "power": "medium",
        "timeout": limit,
        "deadline": limit,
        "silence": SILENCE_S,
        "profile": owner_profile("ci"),
        "cwd": conflict.tree,
        "add_dirs": list(dirs),
    }


def conflict_args(conflict: Conflict) -> dict[str, Any]:
    """What the prompt of that turn reads."""
    return {
        "branch": conflict.branch,
        "repo": conflict.repo,
        "onto": conflict.onto,
        "files": conflict.files,
        "answer": conflict.answer,
        "result_schema": schema_block(MergeFixResult),
    }


__all__ = ["conflict_args", "conflict_turn"]
