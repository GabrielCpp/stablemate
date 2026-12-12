"""One turn rewrites an epic's stories, and the run commits what it wrote."""
from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import PositiveInt
from workhorse.pyflow import Continue, Done, Workflow, dry_run
from workhorse_workflows.coder.resolve import Resolve
from workhorse_workflows.coder.work_item import story_folder as paths
from workhorse_workflows.coder.role import role as roles
from workhorse_workflows.coder.role.turn_limit import TURN_MINUTES, turn_seconds
from workhorse_workflows.coder.shared.queue import resolve_launch
from workhorse_workflows.coder.shared.schemas.queue import ReplanResult
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.coder.work_item.story import (
    prepare_story,
    resolve_workspace_dirs,
    workspace_dirs,
)
from workhorse_workflows.coder.shared.worktree import snapshot_worktree_state
from workhorse_workflows.coder.shared.story_commit import check_repos_clean, commit_leftovers
from workhorse_workflows.coder.work_item import Work, epic_of, story_of


@dry_run(work={"item": {"id": "dry-run-story", "kind": "story", "payload": {"epic": "dry-run-epic"}}})
class Replan(Workflow):
    """Rewrite the stories of one item's epic and commit them, leaving the work list to the owner."""

    work: Work
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    turn_minutes: PositiveInt = TURN_MINUTES

    ENGINE_WORKTREE: ClassVar[bool] = False
    injects: ClassVar[tuple[str, ...]] = paths.RUN_SETTINGS

    @property
    def _epic(self) -> str:
        return epic_of(self.work.item) or self.ctx.story_epic

    def setup(self) -> StoryPaths:
        self.call(resolve_workspace_dirs)
        return self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))

    def labels(self) -> dict[str, str]:
        return {"work_id": self.work.item.id}

    def start(self) -> Continue:
        self.call(snapshot_worktree_state)
        return Continue(None, self.rewrite, work=self.work)

    def rewrite(self, work: Work) -> Continue:
        self.logger.info("replanning epic %s", self._epic, extra={"activity": True})
        turn = roles.turn(self, "replan-epic", returns=ReplanResult)
        result: ReplanResult = self.agent(
            turn.prompt,
            returns=turn.returns,
            power="high",
            timeout=turn_seconds(self.turn_minutes),
            session=f"replan:{work.item.id}",
            add_dirs=workspace_dirs(self),
            args=turn.args
            | {
                "epic": self._epic,
                "story_slug": self.ctx.story_slug,
                "story_id": self.ctx.story_id,
                "story_path": self.ctx.story_path,
                "spec_dir": self.ctx.spec_dir,
                "operator_context": work.note,
            },
        )
        if result.status == "blocked":
            answer = self.handoff(Resolve, ask=work.told(result.notes))
            return Continue(result, self.rewrite, work=work.told(answer))
        return Continue(result, self.commit)

    def commit(self) -> Done:
        story = self.ctx
        state = self.call(check_repos_clean, story.story_slug, story.spec_dir, list(self.output(snapshot_worktree_state).entries))
        if not state.clean:
            self.call(
                commit_leftovers,
                self._epic,
                story.story_slug,
                story.spec_dir,
                state.dirty,
                story_id=story.story_id,
            )
        self.call(resolve_launch, self._epic, mode="epic")
        return Done(None)


__all__ = ["Replan"]
