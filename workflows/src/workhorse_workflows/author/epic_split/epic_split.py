"""Epic Split: cut the request into epics in coding order."""
from __future__ import annotations

from pathlib import Path

from workhorse.pyflow import Continue, Done, WorkflowFailed, dry_run
from workhorse_workflows.author.epic_split.epics import milestone_epics, name_epics
from workhorse_workflows.author.epic_split.value import EpicOrder, Epics
from workhorse_workflows.author.judge.value import defects_text
from workhorse_workflows.author.milestone_line.artifacts import commit_folders, dirty_paths, folder_of, outside, turn_settings
from workhorse_workflows.author.milestone_line.split import Split
from workhorse_workflows.author.request.request import load_milestone, request_text
from workhorse_workflows.author.request.value import Milestone, Request
from workhorse_workflows.kit.paths import find_repo_root
from workhorse_workflows.kit.schema import schema_block


@dry_run(request={"lines": [], "decisions": [], "tradeoffs": []})
class EpicSplit(Split):
    """Write the epics of the milestone, and commit them."""

    request: Request

    def setup(self) -> Milestone:
        """Find the milestone the epics belong to."""
        return self.call(load_milestone, self.milestone, amend=self.amend)

    def write(self) -> Continue:
        """Run one turn that writes the epics, or repairs them for the defects."""
        folder = self.call(folder_of).path
        before = self.call(dirty_paths).paths
        reworking = bool(self.defects)
        settings = turn_settings(self.turn_minutes)
        epics = self.call(milestone_epics, self.ctx.name, amend=self.amend) if reworking else Epics(epics=[])
        order: EpicOrder
        args = {
            "milestone": f"{self.ctx.folder}/milestone.md",
            "code_root": str(find_repo_root(self.repo_dir)),
            "request": request_text(self.request),
            "epics": "\n\n".join(f"{e.id} {e.title} {e.lines}\n{e.change}" for e in epics.epics),
            "defects": defects_text(self.defects),
            "result_schema": schema_block(EpicOrder),
        }
        if reworking:
            order = self.agent(
                "epic_split/prompts/rework-epics.md",
                returns=EpicOrder,
                args=args,
                **settings,
            )
        else:
            order = self.agent(
                "epic_split/prompts/write-epics.md",
                returns=EpicOrder,
                args=args,
                **settings,
            )
        stray = outside(self.call(dirty_paths).paths, before, folder)
        if stray:
            raise WorkflowFailed(f"epic split changed files outside {folder}: {', '.join(stray)}")
        return Continue(order, self.commit, order=order.epics).because("turn done: name the epics")

    def commit(self, order: list[str]) -> Done:
        """Name the epics on the milestone in coding order, commit them and return them."""
        epics = self.call(name_epics, self.ctx.name, order, amend=self.amend)
        folder = self.call(folder_of).path
        message = f"author: epics of milestone {Path(self.ctx.folder).name}"
        self.call(commit_folders, message, [folder, f"{self.ctx.folder}/milestone.md"])
        return Done(epics).because("epics committed")


__all__ = ["EpicSplit"]
