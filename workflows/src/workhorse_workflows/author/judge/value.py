"""The values Judge takes and returns."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field
from workhorse.pyflow import dry_run
from workhorse_workflows.author.epic_split.value import Epic
from workhorse_workflows.author.story_split.value import Story


class Defect(BaseModel):
    """One thing a split breaks."""

    kind: Literal["wrong", "missing", "extra"] = Field(
        description="`wrong` contradicts what it names, `missing` names a line or decision nothing holds, `extra` serves no covered line."
    )
    breaks: str = Field(description="The request line, the decision or the book statement the split breaks, by id.")
    target: str = Field(description="The epic or the story at fault, and the line in it.")
    repair: str = Field(description="What to write instead.")

    def text(self) -> str:
        """One line a writer reads."""
        return f"- {self.kind} {self.breaks} at {self.target}: {self.repair}"


@dry_run(defects=[])
class Report(BaseModel):
    """What Judge found: clean when no defect stands."""

    defects: list[Defect] = Field(description="Every defect that blocks, none when the split is clean.")


class StoriesSplit(BaseModel):
    """One epic with the stories written for it."""

    epic: Epic = Field(description="The epic the stories cut.")
    stories: list[Story] = Field(description="The stories in coding order.")


class GapSplit(BaseModel):
    """The milestone's epics with the places of its pages that no story delivers."""

    epics: list[Epic] = Field(description="The epics of the milestone.")
    gaps: list[str] = Field(description="Each place no story delivers, as a story's `delivers` list names it.")


def defects_text(defects: list[Defect]) -> str:
    """The defects as the lines a writer reads, or `none`."""
    return "\n".join(d.text() for d in defects) or "none"


__all__ = ["Defect", "GapSplit", "Report", "StoriesSplit", "defects_text"]
