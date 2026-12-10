"""The dev lane's models: the dev owner's readiness claim, its review's findings, and their settlement."""
from __future__ import annotations

from typing import Literal

from pydantic import Field
from workhorse.pyflow import dry_run

from workhorse_workflows.coder.shared.schemas._base import CoderResult
from workhorse_workflows.coder.shared.schemas.dev import PlanFields


class FollowUp(CoderResult):
    """Undone product work on this story's feature that the working slice does not need, filed as a record on the debt register rather than done on the side."""

    title: str = Field(description="What the work is, in one line a person can act on.")
    reason: str = Field(
        description="Why the slice works without it, and what it would improve."
    )
    repo: str = Field(
        default="",
        description="The repository of the workspace the work sits in, by the name the "
        "workspace gives it. Leave it empty only when the run has one repository.",
    )
    area: str = Field(
        pattern=r"^[a-z0-9][a-z0-9-]*$",
        description="The module or service area the work sits in, as one lowercase kebab "
        "word such as `billing` or `auth`. Never a file path: the files go in `symbols`.",
    )
    pattern: str = Field(
        description="The kind of fix the work calls for, as a short lowercase kebab phrase "
        "such as `extract-module` or `widen-api`.",
    )
    symbols: list[str] = Field(
        default=[],
        description="The files or symbols the work touches.",
    )


class Departure(CoderResult):
    """One change the build made to the plan, and the advice it rests on."""

    change: str = Field(
        description="What the build does differently from the plan, and where `plan.md` now records it."
    )
    reason: str = Field(
        description="Why building the plan as written would fail a criterion or a gate."
    )
    advice: str = Field(
        default="",
        description="The advisor's answer, copied as given, and why you did not follow it if you "
        "did not. Empty only when no advisor is offered.",
    )


class Consult(CoderResult):
    """One question the review put to the advisor before declining a finding."""

    finding: str = Field(description="The id of the finding, as the answer file heads it.")
    question: str = Field(description="The question you asked, in one line.")
    advice: str = Field(
        description="The advisor's answer, copied as given, and why you did not follow it if you did not."
    )


@dry_run(status="ready")
class PlanResult(PlanFields):
    """`dev/prompts/dev-plan.md`: the plan phase's claim that the plan files are written."""

    status: Literal["ready", "blocked", "replan"] = Field(
        description="`ready` when `plan.md` and its service files are written and committed. "
        "`blocked` when something only the operator can decide stops you, and you have tried "
        "every route the repository itself offers. `replan` when the story cannot be built as "
        "written: it contradicts the epic or a settled decision, and `notes` says what must change.",
    )
    notes: str = Field(
        default="",
        description="What the plan decided and where it is recorded. On `blocked`, the one "
        "question that would unblock you and what you ruled out before asking it.",
    )


@dry_run(status="ready")
class BuildResult(CoderResult):
    """`dev/prompts/dev-implement.md`: the build phase's claim that the plan is built."""

    status: Literal["ready", "blocked"] = Field(
        description="`ready` when every planned change is built and committed, every gate the "
        "plan declares ran green in your last pass. `blocked` when something only the operator can decide stops you, and you "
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
        "gate the plan declares ran green in your last pass. `blocked` when something only "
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
    "Consult",
    "Departure",
    "FollowUp",
    "PlanResult",
    "DevResult",
    "Settlement",
]
