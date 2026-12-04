"""Story-level edit entry point; epic-edit owns the resulting reconciliation."""
from __future__ import annotations

from typing import Literal

from workhorse.pyflow import Done, Workflow, dry_run
from workhorse_workflows.author.epic_edit import EpicEdit
from workhorse_workflows.author.shared.nodes import load_config
from workhorse_workflows.author.shared.schemas import Config
from workhorse_workflows.author.story_edit.nodes import resolve_story_intent


@dry_run(epic="dry-run", record="dry run")
class StoryEdit(Workflow):
    """Translate one story add/remove command into an epic-edit handoff."""

    action: Literal["add", "remove"] = "add"
    epic: str = ""
    record: str = ""
    story: str = ""
    reason: str = ""
    force: bool = False
    operator_mode: Literal["auto", "human", "operator"] = "auto"

    def setup(self) -> Config:
        return self.call(load_config, mode="story-edit")

    def labels(self) -> dict[str, str]:
        work_id = self.story if self.action == "remove" else self.epic
        return {"work_id": work_id, "epic": self.epic, "progress": "reconciling epic scope"}

    def start(self) -> Done:
        intent = self.call(
            resolve_story_intent,
            self.action,
            self.epic,
            self.story,
            self.record,
            self.reason,
            self.force,
        )
        result = self.handoff(
            EpicEdit,
            intent=intent,
            operator_mode=self.operator_mode,
        )
        return Done(result).because("the epic edit ran")


__all__ = ["StoryEdit"]
