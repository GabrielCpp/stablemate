"""Story Split: cut one epic into its stories and write each one whole."""
from __future__ import annotations

from workhorse.pyflow import Continue, Done, WorkflowFailed, dry_run
from workhorse_workflows.author.epic_split.value import Epic
from workhorse_workflows.author.judge.value import defects_text
from workhorse_workflows.author.milestone_line.artifacts import commit_folders, dirty_paths, folder_of, outside, turn_settings
from workhorse_workflows.author.milestone_line.split import Split
from workhorse_workflows.author.request.request import read_request, request_text, select_milestone
from workhorse_workflows.author.request.value import Milestone
from workhorse_workflows.author.story_split.design import design_pages, undelivered
from workhorse_workflows.author.story_split.stories import read_stories
from workhorse_workflows.author.story_split.value import StoryOrder
from workhorse_workflows.kit.paths import find_book_root, find_repo_root, ostler_for
from workhorse_workflows.kit.schema import schema_block


@dry_run(epic={"id": "dry-run-epic", "title": "", "change": "", "lines": []})
class StorySplit(Split):
    """Write every story of one epic, and commit them."""

    epic: Epic

    def setup(self) -> Milestone:
        """Find the milestone and read its request."""
        milestone = self.call(select_milestone, self.milestone)
        self.call(read_request, milestone.folder)
        return milestone

    def labels(self) -> dict[str, str]:
        """The epic whose stories are written."""
        return {"epic": self.epic.id}

    def write(self) -> Continue:
        """Run one turn that writes the stories of the epic, or repairs them for the defects."""
        folder = self.call(folder_of, epic=self.epic.id).path
        before = self.call(dirty_paths).paths
        reworking = bool(self.defects)
        settings = turn_settings(self.turn_minutes)
        stories = self.call(read_stories, self.epic.id, []) if reworking else None
        pages = self.call(design_pages, self.ctx.name).pages
        places = self.call(undelivered, self.ctx.name).places
        order: StoryOrder
        args = {
            "milestone": self.ctx.folder,
            "code_root": str(find_repo_root(self.repo_dir)),
            "book_root": str(find_book_root(self.repo_dir)),
            "books": ", ".join(sorted(ostler_for(self.repo_dir).service_books())) or "none",
            "epic": f"{self.epic.id} {self.epic.title}\nlines: {', '.join(self.epic.lines)}\n{self.epic.change}",
            "epic_folder": folder,
            "epic_id": self.epic.id,
            "request": request_text(self.output(read_request), self.epic.lines),
            "design": "\n".join(f"- `{p.page}` {p.title}: {', '.join(p.paths) or 'places no file'}" for p in pages) or "none",
            "places": "\n".join(f"- `{place}`" for place in places) or "none",
            "stories": "\n".join(f"- {s.id} {s.title} `{s.path}` lines: {', '.join(s.lines)}" for s in stories.stories)
            if stories
            else "none",
            "defects": defects_text(self.defects),
            "result_schema": schema_block(StoryOrder),
        }
        if reworking:
            order = self.agent(
                "story_split/prompts/rework-stories.md",
                returns=StoryOrder,
                args=args,
                **settings,
            )
        else:
            order = self.agent(
                "story_split/prompts/write-stories.md",
                returns=StoryOrder,
                args=args,
                **settings,
            )
        stray = outside(self.call(dirty_paths).paths, before, folder)
        if stray:
            raise WorkflowFailed(f"story split changed files outside {folder}: {', '.join(stray)}")
        return Continue(order, self.commit, order=order.stories, folder=folder).because("turn done: read the stories")

    def commit(self, order: list[str], folder: str) -> Done:
        """Read the stories in coding order, commit them and return them."""
        stories = self.call(read_stories, self.epic.id, order)
        self.call(commit_folders, f"author: stories of epic {self.epic.id}", [folder])
        return Done(stories).because("stories committed")


__all__ = ["StorySplit"]
