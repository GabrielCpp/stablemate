"""One dev owner plans and builds a work item on one conversation, and the run lints it."""
from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar, Literal

from pydantic import PositiveInt
from workhorse.pyflow import AgentTimeout, Continue, Done, Workflow, dry_run

from workhorse_workflows.coder.qa.nodes import covered_services
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.dev.gates import failures
from workhorse_workflows.coder.dev.report import cases_text, plan_arg, report_text
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.role import role
from workhorse_workflows.coder.run_branch.branch import resolve_trunk
from workhorse_workflows.coder.dev.conversation import (
    brief_dir,
    brief_holds,
    brief_ledger,
    needs_brief,
    opening_phase,
    record_brief,
    reset_briefs,
    story_chain,
)
from workhorse_workflows.coder.role.turn_limit import (
    CUT_CONTINUE_NOTE,
    SILENCE_S,
    TURN_MINUTES,
    cut_notes,
    owner_profile,
    turn_seconds,
)
from workhorse_workflows.coder.dev.plan import record_plan, resolve_impl_context
from workhorse_workflows.coder.resolve.resolution import product_dir
from workhorse_workflows.coder.dev.result import BuildResult, PlanResult
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.coder.dev.service_check import declared_services
from workhorse_workflows.coder.qa.stack import ensure_stack, release_copy, stack_builds
from workhorse_workflows.coder.work_item.story import (
    guard_story_file,
    prepare_story,
    resolve_workspace_dirs,
    workspace_dirs,
)
from workhorse_workflows.coder.run_branch.story_commit import (
    check_repos_clean,
    commit_leftovers,
    commit_plan_record,
)
from workhorse_workflows.coder.run_branch.leftover import snapshot_worktree_state
from workhorse_workflows.coder.work_item import Outcome, Work, epic_of, labels_of, story_of
from workhorse_workflows.kit import (
    current_branch,
    book_args,
    find_repo_root,
)



@dry_run(work={"item": {"id": "dry-run-story", "kind": "story", "payload": {"epic": "dry-run-epic"}}})
class Dev(Workflow):
    """Dev one work item: plan it, write the simplest code that holds its cases, and lint that code until its gates pass."""

    ENGINE_WORKTREE: ClassVar[bool] = False

    work: Work
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    target_env: Literal["local", "dev"] = "local"
    turn_minutes: PositiveInt = TURN_MINUTES

    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS

    INFRA_NODES: ClassVar[frozenset[Any]] = frozenset({ensure_stack, release_copy})

    def setup(self) -> StoryPaths:
        """Resolve the item's story to paths and the workspace to directories."""
        self.call(resolve_workspace_dirs)
        story = self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))
        self.call(guard_story_file, story)
        return story

    def labels(self) -> dict[str, str]:
        """Which work item this run is on: what the run's activity line shows."""
        return labels_of(self.work.item)

    @property
    def _turn_s(self) -> float:
        return turn_seconds(self.turn_minutes)

    @property
    def _state_dir(self) -> Path:
        return self.run_dir

    @property
    def _branch(self) -> str:
        """The branch the run works on in this checkout, or nothing while the checkout sits on trunk."""
        root = find_repo_root(self.repo_dir)
        branch = current_branch(root)
        return "" if branch == resolve_trunk(root) else branch

    def _story_args(self, work: Work) -> dict[str, Any]:
        covered = self.call(
            covered_services, list(self.ctx.story_services),
            story_slug=self.ctx.story_slug, story_id=self.ctx.story_id,
        ).services
        return {
            "story_slug": self.ctx.story_slug,
            "story_id": self.ctx.story_id,
            "epic": self.ctx.story_epic or epic_of(work.item),
            "story_path": self.ctx.story_path,
            "story_services": self.ctx.story_services,
            "spec_dir": self.ctx.spec_dir,
            "branch": self._branch,
            "spec_book_paths": list(story_folder.spec_book_paths(self.ctx.spec_dir)),
            "book_services": list(covered),
            "product_dir": str(product_dir(self.repo_dir)),
            **book_args(self.repo_dir),
        }

    def start(self) -> Continue:
        """Plan the item, or build at once when it comes back with cases found since its plan."""
        reset_briefs(self._state_dir, self.work.item.id)
        self.call(snapshot_worktree_state)
        work = self.work.facing([])
        if self.work.problems:
            return Continue(None, self.build, work=work)
        return Continue(None, self.plan, work=work)

    def _power(self, phase: str) -> str:
        """The plan runs on the profile's highest tier. The build runs cheaper only when an advisor can answer its design calls."""
        if phase == "plan" or not self.has_delegate("advisor"):
            return "max"
        return "high"

    def _turn(self, phase: str, work: Work) -> Any:
        turn = (
            role.turn(self, "dev-plan", returns=PlanResult)
            if phase == "plan"
            else role.turn(self, "dev-build", returns=BuildResult)
        )
        returns = turn.returns
        report = "\n\n".join(work.problems)
        chain = story_chain(self.ctx.story_slug)
        session = self.chain_session(chain)
        item_id = work.item.id
        ledger = brief_ledger(self._state_dir, item_id)
        folder = brief_dir(self._state_dir, item_id)
        brief = folder / f"{phase}.md"
        opener = opening_phase(ledger, session)
        args = (
            turn.args
            | self._story_args(work)
            | {
                "brief_path": str(brief),
                "note": work.note,
                "report": report,
                "cases": cases_text(self.work.problems),
                "advisor": self.has_delegate("advisor"),
                "services": self.call(declared_services).text,
                "opening_brief": str(folder / f"{opener}.md") if opener else "",
            }
        )

        known = bool(work.note) and brief_holds(brief, work.note)

        def rebrief() -> str:
            text = self.render_prompt(turn.prompt, args | {"opening_brief": ""})
            brief.write_text(text, encoding="utf-8")
            return text

        shared: dict[str, Any] = {
            "returns": returns,
            "power": self._power(phase),
            "timeout": self._turn_s,
            "deadline": self._turn_s,
            "silence": SILENCE_S,
            "profile": owner_profile("dev"),
            "session": chain,
            "rebrief": rebrief,
            "add_dirs": workspace_dirs(self),
        }
        try:
            if needs_brief(ledger, phase, session):
                folder.mkdir(parents=True, exist_ok=True)
                brief.write_text(self.render_prompt(turn.prompt, args), encoding="utf-8")
                result = self.agent(turn.prompt, args=args, **shared)
            else:
                result = self.agent(
                    "dev/prompts/dev-follow-up.md",
                    args={
                        **self._story_args(work),
                        "phase": phase,
                        "brief_path": str(brief),
                        "report": report,
                        "note": "" if report and known else work.note,
                    },
                    **shared,
                )
                if work.note not in ("", CUT_CONTINUE_NOTE) and not known:
                    text = self.render_prompt(turn.prompt, args | {"opening_brief": "", "report": ""})
                    brief.write_text(text, encoding="utf-8")
        except AgentTimeout:
            record_brief(self._state_dir, item_id, phase, self.chain_session(chain))
            raise
        record_brief(self._state_dir, item_id, phase, self.chain_session(chain))
        return result

    def _cut(self, exc: AgentTimeout, work: Work, turn: str, state: str) -> Continue:
        """Continue a turn cut at its allowance once on its session, and ask the operator when the next one is cut too."""
        if exc.deadline_s is not None and work.note != CUT_CONTINUE_NOTE:
            self.logger.info("%s was cut at its allowance; continuing once on its session", turn)
            return Continue(None, getattr(self, state), work=work.told(CUT_CONTINUE_NOTE))
        return Continue(
            None,
            self.operator,
            question=cut_notes(turn, exc),
            state=state,
            value=work.told(""),
            mode="operator",
        )

    def plan(self, work: Work) -> Continue | Done:
        """Run the plan turn on the profile's highest tier, and record its plan before any product code."""
        self.logger.info("planning %s", work.item.id, extra={"activity": True})
        try:
            result = self._turn("plan", work)
        except AgentTimeout as exc:
            return self._cut(exc, work, "The plan turn", "plan")
        if result.status == "blocked":
            return self._ask(result.notes, "plan", work)
        recorded = self.call(
            record_plan, plan_arg(result), self.ctx.spec_dir, story_services=list(self.ctx.story_services)
        )
        if recorded.status == "invalid":
            return self._ask(f"The plan's service paths did not validate: {recorded.errors}", "plan", work)
        self.call(
            commit_plan_record,
            self.ctx.story_epic,
            self.ctx.story_slug,
            self.ctx.spec_dir,
            story_id=self.ctx.story_id,
        )
        self.call(resolve_impl_context, self.ctx.spec_dir, plan=recorded.document)
        return Continue(result, self.build, work=work.told(""))

    @churn_detector(max=4)
    def build(self, work: Work) -> Continue:
        """Run one turn that leaves the simplest code holding every case, with the red gates of the last lint in hand."""
        self.logger.info("building %s", work.item.id, extra={"activity": True})
        try:
            result = self._turn("build", work)
        except AgentTimeout as exc:
            return self._cut(exc, work, "The build turn", "build")
        if result.status == "blocked":
            return self._ask(result.notes, "build", work)
        return Continue(result, self.lint, work=work.facing([]))

    def lint(self, work: Work) -> Continue | Done:
        """Commit the build and run every check over it. Send all that failed back to the build, or finish."""
        self._commit_rest()
        problems = [f"Stack build: {problem}" for problem in self.call(stack_builds).problems]
        problems += [report_text(failure) for failure in failures(self, 0)]
        if problems:
            return Continue(None, self.build, work=work.facing(problems))
        self._commit_rest()
        return Done(Outcome(status="passed"))

    def _commit_rest(self) -> None:
        """Commit what the build or a check left uncommitted, because the repository checks read finished work only."""
        state = self.call(
            check_repos_clean,
            self.ctx.story_slug,
            self.ctx.spec_dir,
            list(self.output(snapshot_worktree_state).entries),
            skip_artifacts=True,
        )
        if not state.clean:
            self.call(
                commit_leftovers,
                self.ctx.story_epic,
                self.ctx.story_slug,
                self.ctx.spec_dir,
                state.dirty,
                story_id=self.ctx.story_id,
            )

    def _ask(self, question: str, state: str, work: Work) -> Continue:
        """Ask through the operator state, and come back to `state` with the answer."""
        return Continue(
            None,
            self.operator,
            question=question,
            state=state,
            value=work,
            mode=self.operator_mode,
        )

    def operator(
        self,
        question: str,
        state: str,
        value: Work,
        mode: Literal["auto", "human", "operator"] = "operator",
    ) -> Continue:
        """Ask through resolve, then enter the state the question came from again, with the answer as the work's note."""
        named = "\n".join([question, "", *value.problems]) if value.problems else question
        answer = self.handoff(Resolve, ask=value.told(named), operator_mode=mode)
        return Continue(None, getattr(self, state), work=value.told(answer))


__all__ = ["Dev"]
