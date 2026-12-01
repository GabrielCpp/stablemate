"""The base of the review flows: the fields and the directories they share."""
from __future__ import annotations

from typing import ClassVar

from pydantic import NonNegativeInt
from workhorse.pyflow import Workflow

from workhorse_workflows.coder.shared import paths
from workhorse_workflows.coder.shared.owner import REVIEW_MINUTES
from workhorse_workflows.coder.shared.schemas.story import WorkspaceDirs
from workhorse_workflows.coder.shared.story import resolve_workspace_dirs


class Reviewing(Workflow):
    """The base of a flow whose agent turns are fresh, capped reading turns."""

    power: str = "high"
    review_minutes: NonNegativeInt = REVIEW_MINUTES

    injects: ClassVar[tuple[str, ...]] = paths.AMBIENT

    def setup(self) -> WorkspaceDirs:
        """Every directory an agent turn in this run may read."""
        return self.call(resolve_workspace_dirs)
