"""The value every subflow is handed, and the value most of them return."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel
from workhorse.worklist import WorkItem

STORY = "story"
FOLLOW_UP = "follow_up"
DEFECT = "defect"

Item = WorkItem


class Work(BaseModel):
    """One story or follow-up being walked, with what the subflow is told about it."""

    item: Item
    note: str = ""
    problems: list[str] = []

    def told(self, note: str) -> Work:
        """This work with `note` as its one text for the subflow."""
        return self.model_copy(update={"note": note})

    def facing(self, problems: list[str]) -> Work:
        """This work with `problems` for the agent turn that must fix them."""
        return self.model_copy(update={"problems": list(problems)})


class Outcome(BaseModel):
    """What a subflow returns to the owner."""

    status: Literal["passed", "refix", "replan"]
    defects: list[Item] = []
    notes: str = ""


__all__ = ["DEFECT", "FOLLOW_UP", "STORY", "Item", "Outcome", "Work"]
