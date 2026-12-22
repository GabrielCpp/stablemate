"""The request a milestone holds."""
from __future__ import annotations

from pydantic import BaseModel, Field
from workhorse.pyflow import dry_run


class RequestLine(BaseModel):
    """One numbered outcome of the milestone."""

    id: str = Field(description="The line's number, such as `R1`.")
    text: str = Field(description="What the release makes true, as the milestone states it.")


class Decision(BaseModel):
    """One decision of the milestone and the lines it serves."""

    id: str = Field(description="The decision's id, such as `D4`.")
    text: str = Field(description="The decision as the milestone states it.")
    lines: list[str] = Field(description="The ids of the request lines it serves.")


@dry_run(name="", folder="")
class Milestone(BaseModel):
    """The approved milestone of the docs root."""

    name: str = Field(description="The milestone's name in the planning graph.")
    folder: str = Field(description="The absolute path of the milestone's folder.")


@dry_run(lines=[], decisions=[], tradeoffs=[])
class Request(BaseModel):
    """The owner's request, the decisions that serve it and the tradeoffs it accepts."""

    lines: list[RequestLine] = Field(description="R1..Rn, each with its text.")
    decisions: list[Decision] = Field(description="Each decision with the lines it serves.")
    tradeoffs: list[str] = Field(description="The accepted tradeoffs, as text.")
    technical: bool = Field(default=False, description="The milestone removes debt and changes nothing a person sees.")


__all__ = ["Decision", "Milestone", "Request", "RequestLine"]
