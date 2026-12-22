"""The base every agent reply and node return in this workflow derives from."""
from __future__ import annotations

from pydantic import Field

from workhorse_workflows.kit.result import Result as _Result

BLOCKED_STATUSES = frozenset({"blocked", "unfixable", "not_passed", "invalid"})


class Finding(_Result):
    """One defect with somewhere to go: where it is and what is wrong there."""

    target: str = Field(
        default="",
        description="Where the defect is, as one string: a repo-relative path, a "
        "`repo/path:line`, or a spec/AC and scenario id. Required — a finding that names no "
        "place to go is a complaint, and the machine downstream cannot route it.",
    )
    issue: str = Field(default="", description="What is wrong there.")


class GateFinding(Finding):
    """One defect a check of the workflow found, with the change its own rule asks for."""

    repair: str = ""


class CoderResult(_Result):
    """Base for every agent reply and node return in the coder workflow."""

    @property
    def blocked(self) -> bool:
        """This node cannot finish and something outside it has to decide."""
        return str(getattr(self, "status", "")).strip().lower() in BLOCKED_STATUSES


__all__ = ["BLOCKED_STATUSES", "CoderResult", "Finding", "GateFinding"]
