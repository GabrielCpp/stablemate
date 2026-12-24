"""The dev lane's model: the builder's claim that the story is built, with the plan the run reads."""
from __future__ import annotations

from typing import Literal

from pydantic import Field
from workhorse.pyflow import dry_run

from workhorse_workflows.coder.dev.value import PlanFields
from workhorse_workflows.coder.qa.value import RuleConflict


@dry_run(status="ready")
class BuildResult(PlanFields):
    """`dev/prompts/dev-build.md`: the builder's claim that the code, its tests and the book hold every case."""

    status: Literal["ready", "blocked"] = Field(
        description="`ready` when the code, its tests and the book hold every case and are committed. "
        "`blocked` when something only the operator can decide stops you, and you have tried "
        "every route the repository itself offers.",
    )
    notes: str = Field(
        default="",
        description="What you built, and the work you left undone. On `blocked`, the one "
        "question that would unblock you and what you ruled out before asking it.",
    )
    conflicts: list[RuleConflict] = Field(
        default=[],
        description="Every pair of written rules that contradict each other on this story, with the "
        "one of higher authority first. You built the criteria and edited neither page.",
    )


__all__ = ["BuildResult"]
