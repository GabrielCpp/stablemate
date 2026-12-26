"""The value every subflow is handed, and the value most of them return."""
from __future__ import annotations

import hashlib
from typing import Any, Literal

from pydantic import BaseModel, model_validator
from workhorse.worklist import WorkItem

STORY = "story"
CASE = "case"

Item = WorkItem


class Work(BaseModel):
    """One story being walked, with what the subflow is told about it."""

    item: Item
    note: str = ""
    problems: list[str] = []

    @model_validator(mode="before")
    @classmethod
    def _from_story_id(cls, value: Any) -> Any:
        """Read a bare story id as the work on that story, so a person can start a subflow with it."""
        return {"item": {"id": value, "kind": STORY}} if isinstance(value, str) and value else value

    def told(self, note: str) -> Work:
        """This work with `note` as its one text for the subflow."""
        return self.model_copy(update={"note": note})

    def facing(self, problems: list[str]) -> Work:
        """This work with `problems` for the agent turn that must hold them."""
        return self.model_copy(update={"problems": list(problems)})


class Outcome(BaseModel):
    """What a subflow returns to the owner."""

    status: Literal["passed", "refix"]
    cases: list[Item] = []
    closed_cases: list[str] = []
    problems: list[str] = []
    remarks: list[Item] = []
    checked: bool = False


def story_of(item: Item) -> str:
    """The story this item belongs to: its own id for a story, else the story its payload names."""
    named = item.payload.get("story")
    if named:
        return str(named)
    return item.id if item.kind == STORY else ""


def epic_of(item: Item) -> str:
    """The epic this item belongs to, from its payload."""
    return str(item.payload.get("epic") or "")


def labels_of(item: Item) -> dict[str, str]:
    """What a flow working on this item is on: the item, its story's id and its epic."""
    return {"work_id": item.id, "story": str(item.payload.get("story_id") or ""), "epic": epic_of(item)}


def case(work: Work, target: str, issue: str, rule: str = "", source: str = "") -> Item:
    """The case `work` must hold, under an id its target and issue fix."""
    key = hashlib.sha256(f"{target}{issue}".encode()).hexdigest()[:8]
    return Item(
        id=f"{work.item.id}/case-{key}",
        kind=CASE,
        status="pending",
        payload={"item": work.item.id, "summary": f"{target}: {issue}", "rule": rule, "source": source},
    )


__all__ = ["CASE", "STORY", "Item", "Outcome", "Work", "case", "epic_of", "story_of"]
