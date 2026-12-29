"""Story Split: cut one epic into its stories and write each one whole."""
from __future__ import annotations

from workhorse.pyflow import Continue, Done, WorkflowFailed, dry_run
from workhorse_workflows.author.epic_split.value import Epic
from workhorse_workflows.author.judge.value import defects_text
from workhorse_workflows.author.milestone_line.artifacts import commit_folders, dirty_paths, folder_of, outside, turn_settings
from workhorse_workflows.author.milestone_line.split import Split
from workhorse_workflows.author.request.request import load_milestone, read_request, request_text
from workhorse_workflows.author.request.value import Milestone
from workhorse_workflows.author.story_split.design import design_pages, undelivered
from workhorse_workflows.author.story_split.stories import changed_done_stories, done_story_snapshots, read_stories
from workhorse_workflows.author.story_split.value import StoryOrder
from workhorse_workflows.kit.paths import find_book_root, find_repo_root, ostler_for
from workhorse_workflows.kit.schema import schema_block


@dry_run(epic={"id": "dry-run-epic", "title": "", "change": "", "lines": []})
class StorySplit(Split):
    """Write every story of one epic, and commit them."""

    epic: Epic

    def setup(self) -> Milestone:
        """Find the milestone and read its request."""
        milestone = self.call(load_milestone, self.milestone, amend=self.amend)
        self.call(read_request, milestone.folder)
        return milestone

    def labels(self) -> dict[str, str]:
        """The epic whose stories are written."""
        return {"epic": self.epic.id}

    def write(self) -> Continue:
        """Run one turn that writes the stories of the epic, or repairs them for the defects."""
        folder = self.call(folder_of, epic=self.epic.id).path
        before = self.call(dirty_paths).paths
        done_before = self.call(done_story_snapshots, self.epic.id) if self.amend else {}
        existing = self.call(read_stories, self.epic.id, []) if (self.defects or self.amend) else None
        reworking = bool(self.defects) or (self.amend and bool(existing and existing.stories))
        settings = turn_settings(self.turn_minutes)
        pages = self.call(design_pages, self.ctx.name, amend=self.amend).pages
        places = self.call(undelivered, self.ctx.name, amend=self.amend).places
        order: StoryOrder
        story_lines = (
            "\n".join(
                f"- {s.id} {s.title} `{s.path}` lines: {', '.join(s.lines)}"
                f"{' [DONE — DO NOT EDIT]' if s.path in done_before else ''}"
                for s in existing.stories
            )
            if existing and existing.stories
            else "none"
        )
        defect_summary = defects_text(self.defects)
        if self.amend and not self.defects and existing and existing.stories:
            defect_summary = (
                "Amend mode: preserve every [DONE — DO NOT EDIT] story untouched; "
                "update pending stories or add new stories to cover the undelivered target places above."
            )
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
            "stories": story_lines,
            "defects": defect_summary,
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
        if done_before:
            touched = self.call(changed_done_stories, done_before)
            if touched:
                raise WorkflowFailed(f"amend modified DONE story(ies): {', '.join(touched)}")
        return Continue(order, self.commit, order=order.stories, folder=folder).because("turn done: read the stories")

    def commit(self, order: list[str], folder: str) -> Done:
        """Read the stories in coding order, commit them and return them."""
        stories = self.call(read_stories, self.epic.id, order)
        self.call(commit_folders, f"author: stories of epic {self.epic.id}", [folder])
        return Done(stories).because("stories committed")


__all__ = ["StorySplit"]
