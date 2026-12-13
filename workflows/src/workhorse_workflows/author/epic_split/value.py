"""The values an epic split returns."""
from __future__ import annotations

from pydantic import BaseModel, Field
from workhorse.pyflow import dry_run


class Epic(BaseModel):
    """One epic the split wrote."""

    id: str = Field(description="The name of the epic's folder.")
    title: str = Field(description="One line.")
    change: str = Field(description="One paragraph of what changes for the person.")
    lines: list[str] = Field(description="The request lines it covers, such as `R1` and `R3`.")


@dry_run(epics=[])
class EpicOrder(BaseModel):
    """The epics the turn wrote, named in coding order."""

    epics: list[str] = Field(description="The id of each epic, in coding order.")


@dry_run(epics=[])
class Epics(BaseModel):
    """The epics of a milestone, in coding order."""

    epics: list[Epic] = Field(description="The epics in coding order.")


__all__ = ["Epic", "EpicOrder", "Epics"]
