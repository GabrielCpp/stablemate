"""What the python book flow's commands and turns say."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class PythonBookReply(BaseModel):
    """What the owner's turn says it did, or what stopped it."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    done: str = ""
    blocked: str = ""


class PythonBookOutcome(BaseModel):
    """The book the run committed, how many laps it took, and each step of a manual the app does not do."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str
    laps: int
    unmarked: str = ""
    app_bugs: tuple[str, ...] = ()
