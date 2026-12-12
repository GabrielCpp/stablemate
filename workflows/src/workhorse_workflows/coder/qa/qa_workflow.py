"""What Book QA and Scenario QA share: one work item, one owner session, one leased stack copy."""
from __future__ import annotations

import hashlib
from typing import Any, ClassVar, Literal

from pydantic import PositiveInt
from workhorse.pyflow import Continue, Workflow, WorkflowFailed

from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.role.turn_limit import TURN_MINUTES, owner_options, turn_seconds
from workhorse_workflows.coder.dev.plan import resolve_impl_context
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.coder.shared.stack import ensure_stack, hold_copy, release_copy, stack_target
from workhorse_workflows.coder.work_item.story import prepare_story
from workhorse_workflows.coder.work_item.story import story_criteria
from workhorse_workflows.coder.run_branch.leftover import snapshot_worktree_state
from workhorse_workflows.coder.work_item import FOLLOW_UP, Work, epic_of, story_of
from workhorse_workflows.kit.qa.runner import copy_lease


class QaWorkflow(Workflow):
    """The base of a subflow that proves one work item through one owner session on one stack copy."""

    work: Work
    target_env: Literal["local", "dev"] = "local"
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    turn_minutes: PositiveInt = TURN_MINUTES

    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS

    ENGINE_WORKTREE: ClassVar[bool] = False

    INFRA_NODES: ClassVar[frozenset[Any]] = frozenset({ensure_stack, hold_copy, release_copy})

    LABEL_PREFIX: ClassVar[str]

    def setup(self) -> StoryPaths:
        """Resolve the item's story to its paths, its spec dir and its services."""
        story = self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))
        if not story.story_path:
            raise WorkflowFailed(f"no story path for {self.work.item.id!r}, so there is nothing to prove.")
        return story

    def labels(self) -> dict[str, str]:
        """Which work item this run is on: what the run's activity line shows."""
        return {"work_id": self.work.item.id}

    @property
    def _session(self) -> str:
        return f"{self.LABEL_PREFIX}:{self.ctx.story_slug}"

    def _lease(self) -> str:
        """The stack copy this run holds: one per run dir, the same across a resume."""
        return copy_lease("qa", hashlib.sha256(str(self.run_dir).encode()).hexdigest()[:12])

    def _preexisting(self) -> list[str]:
        """What was already dirty before this subflow's first turn."""
        return list(self.output(snapshot_worktree_state).entries)

    def _criteria(self) -> list[str]:
        """What this run proves: the repair a follow-up names, else the story's acceptance criteria."""
        if self.work.item.kind == FOLLOW_UP:
            return [str(self.work.item.payload.get("title") or "")]
        return self.call(story_criteria, self.ctx.story_path).criteria

    def _epic(self) -> str:
        return self.ctx.story_epic or epic_of(self.work.item)

    def _dirs(self) -> list[str]:
        """The repos this story's plan touches: every agent turn's `add_dirs`."""
        return list(self.output(resolve_impl_context).affected_repo_paths)

    def _release(self) -> None:
        """Tear down this run's stack copy: the next pass proves changed code, so it builds a new one."""
        target = self.output(stack_target)
        self.call(release_copy, near=target.near, lease=target.lease)

    def _retire(self, status: Literal["passed", "refix"]) -> None:
        """Release the stack copy, and end the owner's session unless the developer takes the defects."""
        self._release()
        if status != "refix":
            self.reset_session(self._session)

    def _owner_options(self, session: str = "") -> dict[str, Any]:
        return owner_options(session or self._session, turn_seconds(self.turn_minutes), self._dirs())

    def _turn_kwargs(self, turn: Any, args: dict[str, Any]) -> dict[str, Any]:
        return {"returns": turn.returns, **self._owner_options(), "args": turn.args | args}

    def operator(
        self, question: str, state: str, value: Work, carry: dict[str, Any] | None = None
    ) -> Continue:
        """Ask through resolve, then enter the state again with the answer as the work's note."""
        answer = self.handoff(Resolve, ask=value.told(question))
        return Continue(None, getattr(self, state), work=value.told(answer), **(carry or {}))


__all__ = ["QaWorkflow"]
