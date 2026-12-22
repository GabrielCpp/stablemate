"""What the steps of join hand each other, and what the Story Line gets back."""
from __future__ import annotations

from workhorse_workflows.coder.qa.value import BaseRed
from workhorse_workflows.coder.role.result import CoderResult
from workhorse_workflows.coder.settle.value import Conflict


class Moved(CoderResult):
    """`move_branch`: the replay that stopped on files or the reason one could not run, else the branch's tip in each repository and whether it owes a play."""

    conflict: Conflict | None = None
    trouble: str = ""
    tips: dict[str, str] = {}
    owed: bool = False


class Played(CoderResult):
    """`play_branch`: the journeys the moved branch fails and the plays that gave no reading."""

    reds: list[BaseRed] = []
    stopped: list[str] = []


class Joined(CoderResult):
    """What join returns: each journey that is red on the new base, or none."""

    reds: list[BaseRed] = []


__all__ = ["Joined", "Moved", "Played"]
