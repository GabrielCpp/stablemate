"""The values a resolve turn reads and returns: the operator's gate and the answer taken from it."""
from __future__ import annotations
from typing import Literal
from pydantic import Field
from workhorse.pyflow import dry_run
from workhorse_workflows.coder.role.result import CoderResult


@dry_run(decision="answered")
class OperatorResolution(CoderResult):
    """`resolve/prompts/resolve-operator.md` — the resolver's report on a block."""

    decision: Literal["answered", "escalated"] = Field(
        description="`answered` only when you can quote something already written that "
        "settles the question, and you have written the answer down. `escalated` for "
        "everything else, including when you are not sure.",
    )

    summary: str = Field(
        default="", description="One line: what was decided, or what is blocking."
    )

    grounded: list[str] = Field(
        default=[],
        description="One line per source that determined an `answered` decision — "
        "`file:line`, and the rule quoted from it. Must be non-empty when you answer: it "
        "is what lets an operator check your work later without redoing it. Empty when "
        "you escalate.",
    )

    record: str = Field(
        default="",
        description="The product page or service decision slug you wrote, or the one you cited. Empty when "
        "escalating.",
    )

    tried: list[str] = Field(
        default=[],
        description="What you investigated and ruled out, one concrete line each: the "
        "command you ran and what it printed, the file you read and what it said, the "
        "hypothesis you tested and why it was wrong. When you escalate this is published "
        "verbatim in the gate a human reads — without it they re-run every dead end you "
        "already paid for.",
    )

    reload: Literal["none", "workflow", "core"] = Field(
        default="none",
        description="Whether this run must reload code at the next state boundary before "
        "rerunning the blocked step. Use `none` when you did not edit ostler, "
        "workhorse_workflows or workhorse. Use `workflow` when you edited editable "
        "ostler or workhorse_workflows code so the run re-imports those packages from "
        "disk and reruns the blocked step on your fix. Use `core` when you edited "
        "workhorse engine code so the run re-execs its process before rerunning the "
        "blocked step. Always `none` when you escalate.",
    )


class OperatorGate(CoderResult):
    """The escalation body a flow hands to `Await` — see `coder.shared.escalation`."""

    body: str = ""
    number: int = 0


class OperatorAnswer(CoderResult):
    """What `<story-folder>/context.md` said once the operator (or the resolver) answered."""

    answered: bool = False
    scope: Literal["story", "epic"] = "story"
    content: str = ""


__all__ = ["OperatorAnswer", "OperatorGate", "OperatorResolution"]
