"""One dev owner plans, builds or repairs a work item on one conversation, and the run lints it."""
from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar, Literal, TypeVar

from pydantic import BaseModel, PositiveInt
from workhorse.pyflow import AgentTimeout, Continue, Done, Workflow, dry_run

from workhorse_workflows.coder.qa.nodes import covered_services
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.dev.gates import first_failure
from workhorse_workflows.coder.dev.report import earlier_text, findings_text, plan_arg, repeats_text, report_text
from workhorse_workflows.coder.dev.settling import settle_failures
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.review.nodes import stored_review
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.role import role
from workhorse_workflows.coder.run_branch.branch import resolve_trunk
from workhorse_workflows.coder.dev.conversation import (
    brief_dir,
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
from workhorse_workflows.coder.dev.result_check import ANSWERS_FILE
from workhorse_workflows.coder.dev.result import BuildResult, DevResult, PlanResult, RedesignResult
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.coder.dev.service_check import declared_services
from workhorse_workflows.coder.qa.stack import ensure_stack, release_copy, stack_builds
from workhorse_workflows.coder.work_item.story import (
    guard_story_file,
    prepare_story,
    resolve_workspace_dirs,
    stamp_specs,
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

T = TypeVar("T", bound=BaseModel)
REVIEW_REFERENCES = {
    "answer_format": "dev/prompts/dev-answer-file.md",
}


@dry_run(work={"item": {"id": "dry-run-story", "kind": "story", "payload": {"epic": "dry-run-epic"}}})
class Dev(Workflow):
    """Dev one work item: plan and build it, or repair the defects handed to it, then lint it until its gates pass."""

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
        covered = list(self.call(covered_services, list(self.ctx.story_services)).services)
        return {
            "story_slug": self.ctx.story_slug,
            "story_id": self.ctx.story_id,
            "epic": self.ctx.story_epic or epic_of(work.item),
            "story_path": self.ctx.story_path,
            "story_services": self.ctx.story_services,
            "spec_dir": self.ctx.spec_dir,
            "answers_file": str(Path(self.ctx.spec_dir) / ANSWERS_FILE),
            "branch": self._branch,
            "spec_book_paths": list(story_folder.spec_book_paths(self.ctx.spec_dir)),
            "book_services": covered,
            "product_dir": str(product_dir(self.repo_dir)),
            **book_args(self.repo_dir),
        }

    def start(self) -> Continue:
        """Plan the item, or repair the defects the owner handed over, with a redesign first where one came back to a repaired file."""
        reset_briefs(self._state_dir, self.work.item.id)
        self.call(snapshot_worktree_state)
        if self.work.problems:
            return Continue(None, self.redesign if self._repeats(self.work) else self.repair, work=self.work)
        return Continue(None, self.plan, work=self.work)

    def _repeats(self, work: Work) -> str:
        """Each file a defect of `work` sits in that an earlier answer already repaired."""
        answers = Path(self.ctx.spec_dir) / ANSWERS_FILE
        return repeats_text(work.problems, answers.read_text(encoding="utf-8") if answers.is_file() else "")

    def _power(self, phase: str) -> str:
        """The plan and the redesign run on the profile's highest tier; the other turns run cheaper only when an advisor can answer their design calls."""
        if phase in ("plan", "redesign") or not self.has_delegate("advisor"):
            return "max"
        return "high"

    def _turn(
        self,
        phase: str,
        work: Work,
        said: dict[str, Any] | None = None,
        references: dict[str, str] | None = None,
    ) -> Any:
        turn = (
            role.turn(self, "dev-plan", returns=PlanResult)
            if phase == "plan"
            else role.turn(self, "dev-redesign", returns=RedesignResult)
            if phase == "redesign"
            else role.turn(self, "dev-implement", returns=BuildResult)
            if phase == "implement"
            else role.turn(self, "dev-repair", returns=DevResult)
            if phase == "repair"
            else role.turn(self, "dev-fix", returns=DevResult)
        )
        returns = turn.returns
        chain = story_chain(self.ctx.story_slug)
        session = self.chain_session(chain)
        item_id = work.item.id
        ledger = brief_ledger(self._state_dir, item_id)
        folder = brief_dir(self._state_dir, item_id)
        brief = folder / f"{phase}.md"
        opener = opening_phase(ledger, session)
        refs = {name: folder / Path(template).name for name, template in (references or {}).items()}
        args = (
            turn.args
            | self._story_args(work)
            | {
                "brief_path": str(brief),
                "note": work.note,
                "advisor": self.has_delegate("advisor"),
                "services": self.call(declared_services).text,
                "opening_brief": str(folder / f"{opener}.md") if opener else "",
            }
            | {name: str(path) for name, path in refs.items()}
            | (said or {})
        )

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
                for name, template in (references or {}).items():
                    refs[name].write_text(self.render_prompt(template, args), encoding="utf-8")
                brief.write_text(self.render_prompt(turn.prompt, args), encoding="utf-8")
                result = self.agent(turn.prompt, args=args, **shared)
            else:
                result = self.agent(
                    "dev/prompts/dev-follow-up.md",
                    args={
                        **self._story_args(work),
                        "phase": phase,
                        "brief_path": str(brief),
                        "report": (said or {}).get("report", ""),
                        "findings": (said or {}).get("findings", ""),
                        "note": work.note,
                    },
                    **shared,
                )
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
        return Continue(result, self.implement, work=work.told(""))

    def implement(self, work: Work) -> Continue:
        """Run the build turn on the plan's conversation."""
        self.logger.info("building %s", work.item.id, extra={"activity": True})
        try:
            result = self._turn("implement", work)
        except AgentTimeout as exc:
            return self._cut(exc, work, "The build turn", "implement")
        if result.status == "blocked":
            return self._ask(result.notes, "implement", work)
        return Continue(result, self.lint, work=work)

    def redesign(self, work: Work) -> Continue:
        """Plan one fix for the whole code a defect came back to, and leave the story's plan as it stands."""
        self.logger.info("redesigning %s", work.item.id, extra={"activity": True})
        said = {
            "findings": findings_text(work.problems),
            "repeats": self._repeats(work),
            "earlier": earlier_text(work.problems, stored_review(self.ctx.spec_dir)),
        }
        try:
            result = self._turn("redesign", work, said)
        except AgentTimeout as exc:
            return self._cut(exc, work, "The redesign turn", "redesign")
        if result.status == "blocked":
            return self._ask(result.notes, "redesign", work)
        return Continue(result, self.repair, work=work.told(""))

    def repair(self, work: Work) -> Continue:
        """Run one turn that fixes each defect handed to it and answers it in the answer file."""
        self.logger.info("repairing %s", work.item.id, extra={"activity": True})
        said = {"findings": findings_text(work.problems)}
        try:
            result = self._turn("repair", work, said, REVIEW_REFERENCES)
        except AgentTimeout as exc:
            return self._cut(exc, work, "The repair turn", "repair")
        self.call(stamp_specs, self.ctx.story_id)
        if result.status == "blocked":
            return self._ask(result.notes, "repair", work)
        return Continue(result, self.lint, work=work)

    def lint(self, work: Work) -> Continue | Done:
        """Run every gate and check each answer to a defect; send what failed to the fix turn, or commit and finish."""
        problems = [f"Stack build: {problem}" for problem in self.call(stack_builds).problems]
        failure = first_failure(self, 0)
        if failure is not None:
            problems.append(report_text(failure))
        problems += settle_failures(self, [_problem_id(line) for line in self.work.problems])
        if problems:
            return Continue(None, self.fix, work=work.facing(problems))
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
        return Done(Outcome(status="passed"))

    @churn_detector(max=3)
    def fix(self, work: Work) -> Continue:
        """Run one turn that fixes what lint named and nothing else."""
        self.logger.info("fixing %s", work.item.id, extra={"activity": True})
        said = {"report": "\n\n".join(work.problems)}
        try:
            result = self._turn("fix", work, said)
        except AgentTimeout as exc:
            return self._cut(exc, work, "The fix turn", "fix")
        if result.status == "blocked":
            return self._ask(result.notes, "fix", work)
        return Continue(result, self.lint, work=work.facing([]))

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


def _problem_id(line: str) -> str:
    """The defect id a problem line opens with."""
    return line.split(": ", 1)[0].strip()


__all__ = ["Dev"]
