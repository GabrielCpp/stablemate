"""The review models: the change under review and the kinds of finding."""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from workhorse_workflows.coder.role.result import CoderResult
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.kit.result import Result

ReviewCategory = Literal[
    "Bug",
    "Security",
    "Contract",
    "Performance",
    "Test",
    "Reuse",
    "Style",
]


class RepoRange(Result):
    """One repository under review: where it is and the range its diff spans."""

    path: str = Field(description="The repository's root directory.")
    base: str = Field(description="The git ref the change is measured from.")
    head: str = Field(description="The full sha the change ends at.")
    dirty: bool = Field(description="Whether the working tree holds changes that no commit carries.")
    commits: list[str] = Field(
        default=[], description="The commits to read, when the range also holds other stories' commits. Empty reads the whole range."
    )
    generated: list[str] = Field(
        default=[], description="The changed paths farrier wrote, which nobody reviews."
    )


class ReviewTarget(CoderResult):
    """`resolve_review_target`: the repositories to review and the story they answer to, when there is one."""

    repos: list[RepoRange] = []
    story_id: str = ""
    story_path: str = ""
    spec_dir: str = ""
    workspace_paths: list[str] = Field(
        default=[], description="Every workspace repo that could be read, the ones with no change included."
    )
    skipped: list[str] = Field(default=[], description="One reason for each repo left out of the review.")
    started: list[str] = Field(default=[], description="Every repo whose branch contains the start a person named.")
    unreadable: bool = Field(default=False, description="Whether a repo was left out because it could not be read.")


class ReviewPaths(StoryPaths):
    """What a review judges: the story when there is one, and else a name for the change."""

    name: str = ""


class Comments(CoderResult):
    """`open_comments`: the file that holds the comments of the review."""

    path: str = ""


__all__ = ["Comments", "RepoRange", "ReviewCategory", "ReviewPaths", "ReviewTarget"]
