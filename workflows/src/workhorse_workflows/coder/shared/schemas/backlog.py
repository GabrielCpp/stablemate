"""The backlog the coder files into."""
from __future__ import annotations

from workhorse_workflows.coder.shared.schemas._base import CoderResult
from workhorse_workflows.coder.shared.schemas.qa import BacklogDrain


class FiledBacklog(CoderResult):
    """The open `qa` records of the run's workspace, and the items a QA run left to file, each by id."""

    filed: dict[str, str] = {}
    items: dict[str, str] = {}


__all__ = ["BacklogDrain", "FiledBacklog"]
