"""The main graph's spine: which stories the run works, on what branch, and what it recorded."""
from __future__ import annotations

from workhorse_workflows.coder.role.result import CoderResult


class RunScope(CoderResult):
    """`begin_run` — the state a previous run left in this run dir, now cleared."""

    cleared: list[str] = []


class LaunchEntry(CoderResult):
    """One story the launch filed: its slug, its ostler id, and the epic it runs under."""

    slug: str = ""
    id: str = ""
    epic: str = ""


class LaunchSet(CoderResult):
    """`resolve_launch` — every story this run works, in the order it works them."""

    entries: list[LaunchEntry] = []


class LaunchChecked(CoderResult):
    """`check_launch` — the milestone the run delivers, its branch, and the parent branch it is stacked on, from the flag or the record of an earlier cut."""

    parent: str = ""
    branch: str = ""
    milestone: str = ""
    continuing: list[str] = []


__all__ = ["LaunchChecked", "LaunchEntry", "LaunchSet", "RunScope"]
