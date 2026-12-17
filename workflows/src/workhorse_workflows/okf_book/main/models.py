"""What the python book flow's commands and turns say."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class PythonBookReply(BaseModel):
    """What the owner's turn says it did, or what stopped it."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    done: str = ""
    blocked: str = ""


class PythonBookOutcome(BaseModel):
    """The book the run committed, and how many laps it took."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str
    laps: int
    unmarked: str = ""
