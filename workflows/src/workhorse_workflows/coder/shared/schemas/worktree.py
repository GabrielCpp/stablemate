"""The shapes a worktree snapshot."""
from __future__ import annotations

from workhorse_workflows.coder.shared.schemas._base import CoderResult


class DirtyAtStart(CoderResult):
    """What was already dirty in the repo when this story started."""

    entries: list[str] = []
    notes: str = ""


__all__ = ["DirtyAtStart"]
