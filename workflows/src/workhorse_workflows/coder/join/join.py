"""`join`: a finished run branch is moved onto its base, and played again there when the move changed it."""
from __future__ import annotations

import hashlib
from typing import Any, ClassVar, Literal

from pydantic import PositiveInt
from workhorse.pyflow import AgentTimeout, Continue, Done, Workflow, dry_run
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.join.move import check_final_split, mark_proved, move_branch, play_branch
from workhorse_workflows.coder.join.value import Joined
from workhorse_workflows.coder.qa.nodes import covered_services
from workhorse_workflows.coder.qa.reports import gate
from workhorse_workflows.coder.qa.stack import ensure_stack, release_copy, stack_target
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.role.turn_limit import TURN_MINUTES
from workhorse_workflows.coder.settle.turn import conflict_args, conflict_turn
from workhorse_workflows.coder.settle.value import Conflict, MergeFixResult
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.work_item.story import resolve_workspace_dirs
from workhorse_workflows.coder.work_item.value import WorkspaceDirs
from workhorse_workflows.kit.qa.runner import copy_lease


@dry_run(branch="dry-run-branch")
class Join(Workflow):
    """Move the run branch onto its base in each repository, then prove the whole branch there when something moved it."""

    branch: str
    always_play: bool = False
    milestone: str = ""
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    turn_minutes: PositiveInt = TURN_MINUTES

    ENGINE_WORKTREE: ClassVar[bool] = False
    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS
    INFRA_NODES: ClassVar[frozenset[Any]] = frozenset({ensure_stack, release_copy})

    def setup(self) -> WorkspaceDirs:
        """Every directory a conflict turn may read: the workspace repos plus the docs."""
        return self.call(resolve_workspace_dirs)

    def start(self, answer: str = "") -> Continue | Done:
        """Move the branch, then play it when it owes a play."""
        moved = self.call(move_branch, self.branch)
        if moved.trouble:
            return Continue(moved, self.operator, question=moved.trouble, state="start", value=None)
        if moved.conflict is not None:
            return Continue(moved, self.resolve, conflict=moved.conflict.model_copy(update={"answer": answer}))
        if not moved.owed and not self.always_play:
            return Done(Joined()).because("nothing moved the branch since it was proved")
        return Continue(moved, self.play).because("the branch owes a final play")

    @churn_detector(max=3, key=lambda conflict: conflict.repo)
    def resolve(self, conflict: Conflict) -> Continue:
        """Run one agent turn on the conflict, then go on with the move."""
        self.logger.info("resolving %s in %s", conflict.branch, conflict.repo, extra={"activity": True})
        try:
            result = self.agent(
                "settle/prompts/resolve-replay.md",
                returns=MergeFixResult,
                args=conflict_args(conflict),
                **conflict_turn(conflict, self.turn_minutes, self.ctx.dirs),
            )
        except AgentTimeout as exc:
            self.logger.info("the turn on %s was cut: %s", conflict.branch, exc)
            return Continue(None, self.start, answer=conflict.answer).because("the turn was cut")
        return Continue(result, self.start, answer=conflict.answer)

    def play(self) -> Continue | Done:
        """Bring the stack up and play every journey and case the whole branch affects, then verify final split parity."""
        services = self.call(covered_services).services
        if services:
            self.logger.info("playing %s on its new base", self.branch, extra={"activity": True})
            lease = copy_lease("join", hashlib.sha256(str(self.run_dir).encode()).hexdigest()[:12])
            target = self.call(stack_target, self.branch, lease, services=services)
            stack = self.call(ensure_stack, target)
            if stack.ready == "no":
                question = gate("the stack of the final play", f"The stack did not come up at step `{stack.failed_step}`.\n\n{stack.notes}")
                return Continue(stack, self.operator, question=question, state="play", value=None).because("the stack is not up: ask")
            tips = self.output(move_branch).tips
            played = self.call(play_branch, services, target, str(self.run_dir / "play"), tips)
            self.call(release_copy, target)
            if played.reds:
                return Done(Joined(reds=played.reds)).because("the branch is red on its new base")
            if played.stopped:
                listed = "\n".join(f"- {line}" for line in played.stopped)
                question = gate("the final play", f"{self.branch} moved onto its base, and these plays gave no reading there:\n\n{listed}")
                return Continue(played, self.operator, question=question, state="play", value=None).because("the final play gave no reading: ask")
        if self.milestone:
            parity = self.call(check_final_split, self.milestone, branch=self.branch)
            if parity.reds:
                return Done(Joined(reds=parity.reds)).because("final target-split parity failed")
        self.call(mark_proved, self.branch)
        if not services:
            return Done(Joined()).because("no book covers the branch, its CI is the check")
        return Done(Joined()).because("the branch is green on its new base")

    def operator(self, question: str, state: str, value: Conflict | None) -> Continue:
        """Ask the question, then run the state that asked again with the answer."""
        answer = self.handoff(Resolve, ask=question)
        if state == "play":
            return Continue(None, self.start)
        return Continue(None, self.start, answer=answer)


__all__ = ["Join"]
