"""The values a replan returns."""
from __future__ import annotations
from typing import Literal
from pydantic import Field
from workhorse.pyflow import dry_run
from workhorse_workflows.coder.role.result import CoderResult


@dry_run(status="done")
class ReplanResult(CoderResult):
    """`replan_epic`'s reply — the rewrite of the epic the operator's answer forced."""

    status: Literal["done", "blocked"] = Field(
        description="`done` when the epic is re-grounded. `blocked` rather than rewriting it "
        "around a guess: the workflow re-reads these stories immediately after this stage, "
        "so an epic grounded in an invention is executed as though it were ground truth.",
    )
    notes: str = Field(
        default="",
        description="One line on what was re-grounded, or the specific thing the operator's "
        "answer left undecided.",
    )


__all__ = ["ReplanResult"]
