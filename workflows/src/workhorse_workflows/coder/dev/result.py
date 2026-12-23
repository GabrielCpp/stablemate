"""The dev lane's models: the dev owner's readiness claim, its review's findings, and their settlement."""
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
class RedesignResult(CoderResult):
    """`dev/prompts/dev-redesign.md`: the redesign phase's claim that the fix is planned."""

    status: Literal["ready", "blocked"] = Field(
        description="`ready` when `redesign.md` is written and committed. `blocked` when something only the "
        "operator can decide stops you, and you have tried every route the repository itself offers.",
    )
    notes: str = Field(
        default="",
        description="The rule that was broken and the design that holds it. On `blocked`, the one "
        "question that would unblock you and what you ruled out before asking it.",
    )


@dry_run(status="ready")
class BuildResult(CoderResult):
    """`dev/prompts/dev-implement.md`: the build phase's claim that the plan is built."""

    status: Literal["ready", "blocked"] = Field(
        description="`ready` when every planned change is built and committed, every gate the "
        "plan declares ran green in your last pass, apart from a race you filed as older than this story. "
        "`blocked` when something only the operator can decide stops you, and you "
        "have tried every route the repository itself offers.",
    )
    notes: str = Field(
        default="",
        description="What you built and the commands you ran green. On `blocked`, the one "
        "question that would unblock you and what you ruled out before asking it.",
    )


@dry_run(status="ready")
class DevResult(CoderResult):
    """`dev/prompts/dev-repair.md`: the repair phase's claim that every defect handed to it is fixed and answered."""

    status: Literal["ready", "blocked"] = Field(
        description="`ready` when every defect is fixed and answered, and every "
        "gate the plan declares ran green in your last pass, apart from a race you filed as "
        "older than this story. `blocked` when something only "
        "the operator can decide stops you, and you have tried every route the repository "
        "itself offers.",
    )
    notes: str = Field(
        default="",
        description="What you built and the commands you ran green. On `blocked`, the one "
        "question that would unblock you and what you ruled out before asking it.",
    )


class Settlement(CoderResult):
    """One sign-off pass: which finding items held, which were declined, which stay open."""

    settled: list[str] = []
    declined: list[str] = []
    open: list[str] = []
    rejected: dict[str, str] = {}
    errors: list[str] = []


__all__ = [
    "BuildResult",
    "PlanResult",
    "RedesignResult",
    "DevResult",
    "Settlement",
]
