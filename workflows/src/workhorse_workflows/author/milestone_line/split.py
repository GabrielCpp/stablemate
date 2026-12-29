"""Split: the shape the two write subflows share."""
from __future__ import annotations

from typing import ClassVar

from pydantic import PositiveInt
from workhorse.pyflow import Workflow
from workhorse_workflows.author.judge.value import Defect
from workhorse_workflows.coder.role.turn_limit import TURN_MINUTES


class Split(Workflow):
    """A subflow that writes one split of the milestone and starts at its write turn."""

    milestone: str = ""
    defects: list[Defect] = []
    turn_minutes: PositiveInt = TURN_MINUTES
    amend: bool = False

    ENGINE_WORKTREE: ClassVar[bool] = False
    injects: ClassVar[tuple[str, ...]] = ("repo_dir",)
    start_state: ClassVar[str] = "write"


__all__ = ["Split"]
