"""The value every subflow is handed, and the value most of them return."""
from __future__ import annotations

import hashlib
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


def story_of(item: Item) -> str:
    """The story this item belongs to: its own id for a story, else the story its payload names."""
    named = item.payload.get("story")
    if named:
        return str(named)
    return item.id if item.kind == STORY else ""


def epic_of(item: Item) -> str:
    """The epic this item belongs to, from its payload."""
    return str(item.payload.get("epic") or "")


def defect(work: Work, target: str, issue: str, repair: str) -> Item:
    """The defect item open against `work`, under an id its target and issue fix."""
    key = hashlib.sha256(f"{target}{issue}".encode()).hexdigest()[:8]
    return Item(
        id=f"{work.item.id}/defect-{key}",
        kind=DEFECT,
        status="pending",
        payload={"item": work.item.id, "summary": f"{target}: {issue}", "cause": repair},
    )


__all__ = ["DEFECT", "FOLLOW_UP", "STORY", "Item", "Outcome", "Work", "defect", "epic_of", "story_of"]
