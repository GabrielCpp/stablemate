"""The spec flow's models: the spec author and the book gate."""
from __future__ import annotations

from typing import Literal

from pydantic import Field
from workhorse.pyflow import dry_run

from workhorse_workflows.coder.shared.schemas._base import CoderResult


@dry_run(status="documented")
class SpecResult(CoderResult):
    """`spec/prompts/specify-story.md` — the story's behaviour model and the book delta it implies, before any code."""

    status: Literal["documented", "not_required", "blocked", "replan"] = Field(
        description="`documented` when model.md is written and `ostler book check` exits 0 for every service "
        "of the story. "
        "`not_required` when the story changes no observable behaviour, with the reason in "
        "`notes`. `blocked` when a cell needs a product decision that is not yours, named in "
        "`notes`. `replan` when the story cannot be specified as written, with the reason in "
        "`notes`.",
    )
    notes: str = Field(
        default="",
        description="What you decided and why, in one or two sentences, or the reason the "
        "story needs no book change, or the decision that blocks you.",
    )


@dry_run(status="passed")
class DocumentationGate(CoderResult):
    """`verify-story-documentation.py` — the fail-closed conformance and grounding gate."""

    status: Literal["passed", "invalid"] = "invalid"
    notes: str = ""
    failures: list[str] = []


__all__ = [
    "DocumentationGate",
    "SpecResult",
]
