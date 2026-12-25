"""One fresh checker judges a story's change and leaves a failing test for each defect."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, ClassVar, Literal

from pydantic import PositiveInt
from workhorse.pyflow import AgentTimeout, Continue, Done, Workflow, WorkflowFailed, dry_run

from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.dev.plan import resolve_impl_context
from workhorse_workflows.coder.qa.apps import service_apps
from workhorse_workflows.coder.qa.base import read_base_play, write_qa_review
from workhorse_workflows.coder.qa.check import close_check, defect_case, open_check, prove_tests, read_check, remark_item, without_generated
from workhorse_workflows.coder.qa.conflicts import tell_conflicts
from workhorse_workflows.coder.qa.decisions import read_flag_differences
from workhorse_workflows.coder.qa.nodes import BOOK_OUT, PLAN_FILE, covered_services, story_base_of
from workhorse_workflows.coder.qa.reports import gate
from workhorse_workflows.coder.qa.stack import ensure_stack, hold_copy, release_copy, stack_target
from workhorse_workflows.coder.qa.value import BaseRed, CheckProof, QaCheckResult
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.review.comments import record_comments
from workhorse_workflows.coder.review.nodes import resolve_review_target, written_decisions
from workhorse_workflows.coder.review.verdict import judged_findings, review_gaps, unshown_text
from workhorse_workflows.coder.role import role
from workhorse_workflows.coder.role.turn_limit import TURN_MINUTES, cut_notes, owner_options, turn_seconds
from workhorse_workflows.coder.run_branch.leftover import snapshot_worktree_state
from workhorse_workflows.coder.work_item import Outcome, Work, epic_of, labels_of, story_folder, story_of
from workhorse_workflows.coder.work_item.story import prepare_story, story_criteria
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.kit import book_args
from workhorse_workflows.kit.leased_env import scoped_envs
from workhorse_workflows.kit.qa.runner import copy_lease


@dry_run(work={"item": {"id": "dry-run-story", "kind": "story", "payload": {"epic": "dry-run-epic"}}})
class Review(Workflow):
    """Judge the change of one story in a fresh session, and prove each defect with a failing test."""

    work: Work
    target_env: Literal["local", "dev"] = "local"
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    turn_minutes: PositiveInt = TURN_MINUTES

    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS
    ENGINE_WORKTREE: ClassVar[bool] = False
    INFRA_NODES: ClassVar[frozenset[Any]] = frozenset({ensure_stack, hold_copy, release_copy})

    def setup(self) -> StoryPaths:
        """Resolve the item's story to its paths, its spec dir and its services."""
        story = self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))
        if not story.story_path:
            raise WorkflowFailed(f"no story path for {self.work.item.id!r}, so there is nothing to review.")
        return story

    def labels(self) -> dict[str, str]:
        """Which work item this run is on: what the run's activity line shows."""
        return labels_of(self.work.item)

    @property
    def _session(self) -> str:
        return f"review:{self.ctx.story_slug}"

    def _criteria(self) -> list[str]:
        """What the checker judges: the story's acceptance criteria."""
        return self.call(story_criteria, self.ctx.story_path).criteria

    def _base_reds(self) -> list[BaseRed]:
        """The plays of the books as they stood at story start that the story's app failed."""
        return self.call(read_base_play, self.ctx.spec_dir).reds

    def operator(
        self, question: str, state: str, value: Work, mode: Literal["auto", "human", "operator"] = "auto",
    ) -> Continue:
        """Ask through resolve, then enter the state again with the answer as the work's note."""
        answer = self.handoff(Resolve, ask=value.told(question), operator_mode=mode)
        return Continue(None, getattr(self, state), work=value.told(answer)).because("answered: back to the state that asked")

    def start(self, work: Work | None = None) -> Continue | Done:
        """Bring up a stack copy for the story's services and open a new session. A story with no service has no app to try."""
        work = work or self.work
        covered = self.call(
            covered_services, self.ctx.story_services, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id
        )
        if not covered.services:
            self.logger.info("no service of %s has an app to try, so nothing is reviewed", self.ctx.story_slug)
            return Done(Outcome(status="passed", checked=True)).because("no service to try")
        self.call(snapshot_worktree_state)
        self.call(resolve_impl_context, self.ctx.spec_dir)
        self.call(story_base_of, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id, services=covered.services)
        lease = copy_lease("review", hashlib.sha256(str(self.run_dir).encode()).hexdigest()[:12])
        stack = self.call(ensure_stack, self.call(stack_target, self.ctx.story_slug, lease, services=list(covered.services)))
        if stack.ready == "no":
            question = gate("the review stack", f"The stack did not come up at step `{stack.failed_step}`.\n\n{stack.notes}")
            return Continue(stack, self.operator, question=question, state="start", value=work).because("the stack is not up: ask")
        self.reset_session(self._session)
        return Continue(stack, self.check, work=work.facing([])).because("the stack is up")

    def _hold_or_ensure(self, work: Work) -> Continue | None:
        """Hold the stack copy for this turn, or bring it up again when a resume finds it gone."""
        target = self.output(stack_target)
        if self.call(hold_copy, target):
            return None
        stack = self.call(ensure_stack, target)
        if stack.ready == "no":
            question = gate("the review stack", f"The stack did not come up at step `{stack.failed_step}`.\n\n{stack.notes}")
            return Continue(stack, self.operator, question=question, state="check", value=work).because("the stack is not up: ask")
        return None

    def _check_args(self, work: Work, criteria: list[str], reds: list[BaseRed]) -> dict[str, Any]:
        """What the checker reads about the story, its services and what QA left."""
        services = self.output(covered_services).services
        base = self.output(story_base_of)
        spec = Path(self.ctx.spec_dir)
        return {
            "story_path": self.ctx.story_path,
            "spec_dir": self.ctx.spec_dir,
            "story_slug": self.ctx.story_slug,
            "story_id": self.ctx.story_id,
            "epic": self.ctx.story_epic or epic_of(self.work.item),
            **book_args(self.repo_dir),
            "target_env": self.target_env,
            "services": services,
            "story_base": base.base,
            "service_apps": service_apps(self.repo_dir, self.workspace, services, base.bases),
            "base_reds": [red.model_dump() for red in reds],
            "criteria": criteria,
            "written_decisions": self.call(written_decisions, self.ctx.story_id),
            "qa_plan": str(spec / PLAN_FILE),
            "play_reports": str(spec / BOOK_OUT),
            "copies": [held.model_dump() for held in self.output(stack_target).copies],
            "report": "\n\n".join(work.problems),
            "operator_context": work.note,
        }

    @churn_detector(max=2)
    def check(self, work: Work) -> Continue | Done:
        """Run one turn that judges the story and leaves a failing test for each defect, then prove those tests on the builder's code."""
        criteria = self._criteria()
        reds = self._base_reds()
        flags = self.call(read_flag_differences, self.ctx.spec_dir).differences
        services = list(self.output(covered_services).services)
        target = self.output(stack_target)
        if parked := self._hold_or_ensure(work):
            return parked
        change = self.call(resolve_review_target, self.ctx.story_id, self.ctx.story_path, self.ctx.spec_dir, self.ctx.story_slug)
        self.call(open_check, self.ctx.spec_dir, criteria)
        self.logger.info("judging %d criteria of %s", len(criteria), self.ctx.story_slug, extra={"activity": True})
        turn = role.turn(self, "review", returns=QaCheckResult)
        dirs = list(self.output(resolve_impl_context).affected_repo_paths)
        try:
            with scoped_envs(target.env):
                result: QaCheckResult = self.agent(
                    turn.prompt, returns=turn.returns, **owner_options(self._session, turn_seconds(self.turn_minutes), dirs),
                    args=turn.args | self._check_args(work, criteria, reds) | {
                        "flag_differences": [flag.model_dump() for flag in flags],
                        "repos": [repo.model_dump() for repo in change.repos],
                    },
                )
        except AgentTimeout as exc:
            return Continue(None, self.operator, question=cut_notes("The review", exc), state="check", value=work).because("the turn was cut: ask")
        if result.blocked:
            return Continue(result, self.operator, question=result.notes, state="check", value=work).because("the checker is blocked: ask")
        if gaps := review_gaps(result, len(criteria), len(reds), len(flags)):
            self.call(record_comments, self.ctx.spec_dir, result, CheckProof(refused=gaps))
            return Continue(result, self.check, work=work.facing([gate("the review", gaps)])).because("a criterion has no verdict")
        result = without_generated(result, change.repos)
        preexisting = list(self.output(snapshot_worktree_state).entries)
        proof = self.call(prove_tests, self.ctx.spec_dir, result, services, target, self.ctx.story_slug, self.ctx.story_id, preexisting)
        unshown = "" if proof.refused else unshown_text(judged_findings(result, criteria, reds, flags, self.ctx.story_path), proof.record.defects)
        self.call(record_comments, self.ctx.spec_dir, result, proof, unshown)
        if proof.refused:
            return Continue(result, self.check, work=work.facing([gate("the review", proof.refused)])).because("a test was refused")
        if result.conflicts:
            self.call(tell_conflicts, str(self.run_dir), self.ctx.story_slug, result.conflicts)
        self.call(write_qa_review, self.ctx.spec_dir, criteria, result.verdicts, reds, result.base_verdicts, flags, result.flag_verdicts)
        if unshown:
            return Continue(result, self.operator, question=gate("the review", unshown), state="check", value=work.facing([]), mode="operator").because("unmet with no failing test: ask")
        self.call(close_check, self.ctx.spec_dir)
        return self._end(work, criteria)

    def _end(self, work: Work, criteria: list[str]) -> Done:
        """End the review: release the stack copy, and hand back a case per defect and every remark."""
        self.call(release_copy, self.output(stack_target))
        record = self.call(read_check, self.ctx.spec_dir, criteria)
        return Done(Outcome(
            status="refix" if record.defects else "passed",
            cases=[defect_case(work, defect) for defect in record.defects],
            remarks=[remark_item(self.work, remark) for remark in record.remarks],
            checked=True,
        )).because("the story is judged: passed, or back to dev")


__all__ = ["Review"]
