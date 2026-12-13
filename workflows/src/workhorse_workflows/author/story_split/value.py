"""The values a story split returns."""
from __future__ import annotations

from pydantic import BaseModel, Field
from workhorse.pyflow import dry_run


class Story(BaseModel):
    """One story the split wrote."""

    id: str = Field(description="The story's id.")
    title: str = Field(description="One line.")
    path: str = Field(description="The absolute path of the story's `story.md`.")
    lines: list[str] = Field(description="The request lines it covers, such as `R1`.")


@dry_run(stories=[])
class StoryOrder(BaseModel):
    """The stories the turn wrote, named in coding order."""

    stories: list[str] = Field(description="The id of each story, in coding order.")


@dry_run(stories=[])
class Stories(BaseModel):
    """The stories of one epic, in coding order."""

    stories: list[Story] = Field(description="The stories in coding order.")


__all__ = ["Stories", "Story", "StoryOrder"]
