"""The dev lane's models: the plan's and the build's readiness claims."""
from __future__ import annotations

from typing import Literal

from pydantic import Field
from workhorse.pyflow import dry_run

from workhorse_workflows.coder.role.result import CoderResult
from workhorse_workflows.coder.dev.value import PlanFields


@dry_run(status="ready")
class PlanResult(PlanFields):
    """`dev/prompts/dev-plan.md`: the plan phase's claim that the plan files are written."""

    status: Literal["ready", "blocked"] = Field(
        description="`ready` when `plan.md` and its service files are written and committed. "
        "`blocked` when something only the operator can decide stops you, and you have tried "
        "every route the repository itself offers, or when the story cannot be built as written: "
        "it contradicts the epic or a settled decision, and `notes` says what must change.",
    )
    notes: str = Field(
        default="",
        description="What the plan decided and where it is recorded. On `blocked`, the one "
        "question that would unblock you and what you ruled out before asking it.",
    )


@dry_run(status="ready")
class BuildResult(CoderResult):
    """`dev/prompts/dev-build.md`: the build phase's claim that the code holds every case."""

    status: Literal["ready", "blocked"] = Field(
        description="`ready` when the code holds every case and is committed, and every gate the "
        "plan declares ran green in your last pass, apart from a race you filed as older than this story. "
        "`blocked` when something only the operator can decide stops you, and you "
        "have tried every route the repository itself offers.",
    )
    notes: str = Field(
        default="",
        description="What you built and the commands you ran green. On `blocked`, the one "
        "question that would unblock you and what you ruled out before asking it.",
    )


__all__ = [
    "BuildResult",
    "PlanResult",
]
