"""The command that starts a run of author on the approved milestone."""
from __future__ import annotations

from workhorse.cli import console_script
from workhorse.pyflow import Registry
from workhorse_workflows.author import blueprint
from workhorse_workflows.author.epic_split.epic_split import EpicSplit
from workhorse_workflows.author.judge.judge import Judge
from workhorse_workflows.author.milestone_line.milestone_line import Author
from workhorse_workflows.author.story_split.story_split import StorySplit

workflow = (
    Registry("author", package="workhorse_workflows.author")
    .add_blueprints(blueprint)
    .add_flows(epic_split=EpicSplit, story_split=StorySplit, judge=Judge)
)

main = console_script(workflow.entry_point(Author))

__all__ = ["Author", "main", "workflow"]
