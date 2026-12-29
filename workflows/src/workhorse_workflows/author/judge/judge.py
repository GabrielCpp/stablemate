"""Judge: read one split in a fresh session and report what it breaks."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import ClassVar

from pydantic import PositiveInt
from workhorse.pyflow import Continue, Done, Workflow, WorkflowFailed, dry_run
from workhorse_workflows.author import blueprint
from workhorse_workflows.author.epic_split.value import Epics
from workhorse_workflows.author.judge.check import count_journeys, epic_defects, story_defects
from workhorse_workflows.author.judge.value import Defect, GapSplit, Report, StoriesSplit, defects_text
from workhorse_workflows.author.milestone_line.artifacts import dirty_paths, turn_settings
from workhorse_workflows.author.request.request import load_milestone, read_request, request_text
from workhorse_workflows.author.request.value import Milestone
from workhorse_workflows.author.story_shape.story_shape import check_story
from workhorse_workflows.coder.role.turn_limit import TURN_MINUTES
from workhorse_workflows.kit.paths import find_book_root
from workhorse_workflows.kit.schema import schema_block


@blueprint.node
def split_text(logger: logging.Logger, split: Epics | StoriesSplit | GapSplit) -> str:
    """Render one split as the text a reader judges."""
    if not isinstance(split, StoriesSplit):
        epics = [f"Epic {e.id}: {e.title}\nlines: {', '.join(e.lines)}\n{e.change}" for e in split.epics]
        gaps = [f"- `{gap}`" for gap in split.gaps] if isinstance(split, GapSplit) else []
        return "\n\n".join([*epics, *(["Places no story delivers:\n" + "\n".join(gaps)] if gaps else [])])
    head = f"Epic {split.epic.id}: {split.epic.title}\nlines: {', '.join(split.epic.lines)}\n{split.epic.change}"
    stories = [
        f"Story {s.id} (lines: {', '.join(s.lines)})\n{Path(s.path).read_text(encoding='utf-8')}" for s in split.stories
    ]
    return "\n\n".join([head, *stories])


@dry_run(split={"epics": []})
class Judge(Workflow):
    """Check one split, then read it with a fresh turn."""

    split: Epics | StoriesSplit | GapSplit
    milestone: str = ""
    turn_minutes: PositiveInt = TURN_MINUTES
    amend: bool = False

    ENGINE_WORKTREE: ClassVar[bool] = False
    injects: ClassVar[tuple[str, ...]] = ("repo_dir",)
    start_state: ClassVar[str] = "check"

    def setup(self) -> Milestone:
        """Find the milestone and read its request."""
        milestone = self.call(load_milestone, self.milestone, amend=self.amend)
        self.call(read_request, milestone.folder)
        return milestone

    def labels(self) -> dict[str, str]:
        """The epic whose stories are judged, and the id of each story, so a run is found by any story it wrote."""
        if not isinstance(self.split, StoriesSplit):
            return {}
        return {"epic": self.split.epic.id, "stories": " ".join(story.id for story in self.split.stories)}

    def check(self) -> Continue | Done:
        """Report the faults that need no turn, and read the split only when none stands."""
        request = self.output(read_request)
        found: list[Defect]
        if isinstance(self.split, Epics):
            found = epic_defects(request, self.split, self.call(count_journeys, self.ctx.folder))
        elif isinstance(self.split, GapSplit):
            found = []
        else:
            shape = {s.id: self.call(check_story, s, self.ctx.name) for s in self.split.stories}
            found = story_defects(self.split, shape)
        if found:
            self.logger.info("check found %d defect(s):\n%s", len(found), defects_text(found))
            return Done(Report(defects=found)).because("the check found a fault")
        return Continue(None, self.read, before=self.call(dirty_paths).paths).because("no fault: read the split")

    def read(self, before: list[str]) -> Done:
        """Run one fresh turn that reports the defects of the split, and fail when it changed a file."""
        scope = self.split.epic.lines if isinstance(self.split, StoriesSplit) else None
        report: Report = self.agent(
            "judge/prompts/read-gaps.md"
            if isinstance(self.split, GapSplit)
            else "judge/prompts/read-epics.md"
            if isinstance(self.split, Epics)
            else "judge/prompts/read-stories.md",
            returns=Report,
            **turn_settings(self.turn_minutes),
            args={
                "request": request_text(self.output(read_request), scope),
                "split": self.call(split_text, self.split),
                "book_root": str(find_book_root(self.repo_dir)),
                "result_schema": schema_block(Report),
            },
        )
        changed = [p for p in self.call(dirty_paths).paths if p not in before]
        if changed:
            raise WorkflowFailed(f"judge changed files: {', '.join(changed)}")
        self.logger.info("judged: %d defect(s)", len(report.defects))
        return Done(report).because("split read: report what it found")


__all__ = ["Judge"]
