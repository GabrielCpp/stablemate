"""The run plays a story's service books against its code, then one fresh checker checks the story."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, ClassVar, Literal

from pydantic import PositiveInt
from workhorse.pyflow import AgentTimeout, Continue, Done, Workflow, WorkflowFailed, dry_run

from workhorse_workflows.coder.qa.apps import module_name, service_app, service_apps, unproven_changes
from workhorse_workflows.coder.qa.base import play_base, read_base_play, write_qa_review
from workhorse_workflows.coder.qa.check import close_check, defect_case, hold_tests, open_check, prove_tests, read_check, remark_item, without_generated
from workhorse_workflows.coder.qa.conflicts import tell_conflicts
from workhorse_workflows.coder.qa.decisions import book_decisions, gaps_text, read_flag_differences
from workhorse_workflows.coder.qa.dependents import play_dependents
from workhorse_workflows.coder.qa.nodes import (
    AFFECTED_USAGE_EXIT,
    BOOK_OUT,
    ENVIRONMENT_EXIT,
    OUTSIDE_SYSTEM,
    PLAN_FILE,
    book_check,
    book_plan,
    book_scope,
    commit_service_book,
    covered_services,
    owed_summary,
    stamp_books_verified,
    story_base_of,
    write_qa_plan,
)
from workhorse_workflows.coder.qa.overrun import note_overrun
from workhorse_workflows.coder.qa.replay import replay
from workhorse_workflows.coder.qa.reports import changed_tests_text, gate, overran_again_text, overran_text, uncovered_text, unnarrowed_text, unproven_text, unselected_text
from workhorse_workflows.coder.qa.review import judged_findings, review_gaps, unshown_text
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.review.nodes import resolve_review_target, written_decisions
from workhorse_workflows.coder.role import role
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.role.turn_limit import TURN_MINUTES, cut_notes, owner_options, turn_seconds
from workhorse_workflows.coder.dev.plan import resolve_impl_context
from workhorse_workflows.coder.qa.value import BaseRed, BookDecisions, BookPlan, CheckRecord, QaCheckResult
from workhorse_workflows.coder.qa.stack import ensure_stack, hold_copy, release_copy, stack_target
from workhorse_workflows.coder.run_branch.leftover import snapshot_worktree_state
from workhorse_workflows.coder.work_item import Item, Outcome, Work, epic_of, labels_of, story_folder, story_of
from workhorse_workflows.coder.work_item.story import prepare_story, story_criteria
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.kit import book_args, find_book_package
from workhorse_workflows.kit.leased_env import scoped_envs
from workhorse_workflows.kit.qa.runner import copy_lease


@dry_run(work={"item": {"id": "dry-run-story", "kind": "story", "payload": {"epic": "dry-run-epic"}}})
class Qa(Workflow):
    """Prove one work item by a run of the executable book of each service it touches."""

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
            raise WorkflowFailed(f"no story path for {self.work.item.id!r}, so there is nothing to prove.")
        return story

    def labels(self) -> dict[str, str]:
        """Which work item this run is on: what the run's activity line shows."""
        return labels_of(self.work.item)

    @property
    def _session(self) -> str:
        return f"qa-check:{self.ctx.story_slug}"

    def _lease(self) -> str:
        """The stack copy this run holds: one per run dir, the same across a resume."""
        return copy_lease("qa", hashlib.sha256(str(self.run_dir).encode()).hexdigest()[:12])

    def _preexisting(self) -> list[str]:
        """What was already dirty before this subflow's first turn."""
        return list(self.output(snapshot_worktree_state).entries)

    def _criteria(self) -> list[str]:
        """What this run proves: the story's acceptance criteria."""
        return self.call(story_criteria, self.ctx.story_path).criteria

    def _epic(self) -> str:
        return self.ctx.story_epic or epic_of(self.work.item)

    def _dirs(self) -> list[str]:
        """The repos this story's plan touches: every agent turn's `add_dirs`."""
        return list(self.output(resolve_impl_context).affected_repo_paths)

    def _release(self) -> None:
        """Tear down this run's stack copy: the next pass proves changed code, so it builds a new one."""
        target = self.output(stack_target)
        self.call(release_copy, near=target.near, lease=target.lease, services=list(self.output(covered_services).services))

    def _hold_or_ensure(self, work: Work, state: str, carry: dict[str, Any] | None = None) -> Continue | None:
        target = self.output(stack_target)
        if not target.near and not target.env:
            return None
        if self.call(hold_copy, lease=target.lease):
            return None
        stack = self.call(ensure_stack, near=target.near, lease=target.lease, services=list(self.output(covered_services).services))
        if stack.ready == "no":
            question = gate("the QA stack", f"The stack did not come up at step `{stack.failed_step}`.\n\n{stack.notes}")
            return Continue(stack, self.operator, question=question, state=state, value=work, carry=carry)
        return None

    def _end(self, work: Work, status: Literal["passed", "refix"], problems: list[str] | None = None, cases: list[Item] | None = None) -> Done:
        """End the pass: release the stack copy, and say what is red, what the operator answered and what the checker remarked."""
        self._release()
        record = self.call(read_check, self.ctx.spec_dir, self._criteria())
        remarks = [remark_item(self.work, remark) for remark in record.remarks]
        told = [gate("the operator's answer", work.note)] if status == "refix" and work.note else []
        return Done(Outcome(status=status, problems=[*(problems or []), *told], cases=cases or [], remarks=remarks, checked=record.closed))

    def operator(
        self, question: str, state: str, value: Work, carry: dict[str, Any] | None = None,
        mode: Literal["auto", "human", "operator"] = "auto",
    ) -> Continue:
        """Ask through resolve, then enter the state again with the answer as the work's note."""
        answer = self.handoff(Resolve, ask=value.told(question), operator_mode=mode)
        return Continue(None, getattr(self, state), work=value.told(answer), **(carry or {}))

    def start(self, work: Work | None = None) -> Continue | Done:
        """Find the story's covered services, bring a stack copy up for them, and play the old books once. A story that changed product files no book covers goes to the operator, never past the proof."""
        covered = self.call(
            covered_services, self.ctx.story_services, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id
        )
        if not covered.services:
            unproven = self.call(unproven_changes, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id).paths
            if unproven and work is None:
                question = gate("the books this story needs", unproven_text(unproven))
                return Continue(covered, self.operator, question=question, state="start", value=self.work, mode="operator")
            self.logger.info("no service of %s has an executable book, and %s", self.ctx.story_slug, "the operator accepted it" if unproven else "it changed no product file")
            return Done(Outcome(status="passed"))
        work = work or self.work
        self.call(snapshot_worktree_state)
        self.call(resolve_impl_context, self.ctx.spec_dir)
        self.call(story_base_of, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id, services=covered.services)
        target = self.call(stack_target, self.ctx.story_slug, self._lease(), services=list(covered.services))
        stack = self.call(ensure_stack, near=target.near, lease=target.lease, services=list(covered.services))
        if stack.ready == "no":
            question = gate("the QA stack", f"The stack did not come up at step `{stack.failed_step}`.\n\n{stack.notes}")
            return Continue(stack, self.operator, question=question, state="start", value=work)
        self.call(play_base, list(covered.services), target.lease, self.ctx.spec_dir, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id)
        return Continue(stack, self.play, work=work)

    def _check_args(self) -> dict[str, Any]:
        """What the checker reads about the story and its services."""
        return {
            "story_path": self.ctx.story_path,
            "spec_dir": self.ctx.spec_dir,
            "story_slug": self.ctx.story_slug,
            "story_id": self.ctx.story_id,
            "epic": self._epic(),
            **book_args(self.repo_dir),
            "target_env": self.target_env,
            "services": self.output(covered_services).services,
            "story_base": self.output(story_base_of).base,
            "service_apps": service_apps(self.repo_dir, self.workspace, self.output(covered_services).services, self.output(story_base_of).bases),
            "base_reds": [red.model_dump() for red in self._base_reds()],
            "criteria": self._criteria(),
        }

    def _base_reds(self) -> list[BaseRed]:
        """The plays of the books as they stood at story start that the story's app failed."""
        return self.call(read_base_play, self.ctx.spec_dir).reds

    def _red(self, work: Work, name: str, output: str, stopped: list[str]) -> Continue | Done:
        """Hand a red play to the builder, or to the operator when a journey outlived its own limit again after a repair."""
        again = self.call(note_overrun, self.ctx.spec_dir, stopped, list(self.output(covered_services).services)).again if stopped else []
        if again:
            question = gate(name, overran_again_text(again, output))
            return Continue(None, self.operator, question=question, state="play", value=work)
        return self._end(work, "refix", [gate(name, overran_text(stopped, output))])

    def _hold_tests(self, work: Work, record: CheckRecord, accepted: list[str]) -> Continue | Done | None:
        """Run the checker's tests again. A changed test goes to the operator, whose answer accepts it as it stands, and a red one to the builder."""
        with scoped_envs(self.output(stack_target).env):
            held = self.call(hold_tests, record)
        if set(held.changed) - set(accepted):
            question = gate("the checker's tests", changed_tests_text(held.changed))
            return Continue(held, self.operator, question=question, state="play", value=work, carry={"accepted": held.changed}, mode="operator")
        if held.red:
            return self._end(work, "refix", [gate("the checker's tests", text) for text in held.red])
        return None

    def play(self, work: Work, accepted: list[str] | None = None) -> Continue | Done:
        """Check every covered service's book, then play what `ostler book affected` selects from the story's diff. Anything red ends the pass for the builder. All green goes to the checker, or to the stamp when the story was already checked and its tests hold."""
        services = self.output(covered_services).services
        target = self.output(stack_target)
        out_dir = str(Path(self.ctx.spec_dir) / BOOK_OUT)
        plans: list[BookPlan] = []
        decided: list[BookDecisions] = []
        exits: dict[str, int] = {}
        played = False
        if parked := self._hold_or_ensure(work, "play"):
            return parked
        checked = self.call(read_check, self.ctx.spec_dir, self._criteria())
        if checked.closed and (ended := self._hold_tests(work, checked, accepted or [])):
            return ended
        packages = {name: sa.package if (sa := service_app(self.repo_dir, self.workspace, name)) else find_book_package(self.repo_dir) for name in services}
        labels = {name: module_name(package, name) for name, package in packages.items()}
        checks = {name: self.call(book_check, name, story=self.ctx.story_id or self.ctx.story_slug) for name in services}
        if red := [gate(f"ostler book check {labels[name]}", book.output) for name, book in checks.items() if book.exit_code]:
            return self._end(work, "refix", red)
        for name, label in labels.items():
            held = self.call(book_decisions, name, self.ctx.spec_dir, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id)
            decided.append(held)
            if held.gaps:
                self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
                return self._end(work, "refix", [gate(f"ostler book missing {label}", gaps_text(held))])
            plan = self.call(book_plan, name, self.ctx.spec_dir, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id)
            plans.append(plan)
            if plan.exit_code == AFFECTED_USAGE_EXIT or plan.uncovered:
                self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
                text = uncovered_text(name, plan) if plan.exit_code != AFFECTED_USAGE_EXIT else plan.output
                return self._end(work, "refix", [gate(f"ostler book affected {label}", text)])
            scope = self.call(book_scope, name, self._preexisting(), self.ctx.story_slug, self.ctx.story_id)
            owed = [*(plan.owed_reasons if plan.plan == "whole" else []), *([", ".join(scope.shared)] if scope.shared else [])]
            if plan.plan == "whole" and not owed:
                owed = ["the selection could not narrow the story's change"]
            if owed:
                plans[-1] = plan = plan.model_copy(update={"owed": owed_summary(owed), "owed_reasons": owed})
                self.logger.info("owed to the scheduled whole play for %s: %s", name, plan.owed)
            selected, direct_calls = (plan.direct_journeys, plan.direct_only) if plan.direct else (plan.by_journey, plan.only)
            direct_titles = list(dict.fromkeys([*selected, *scope.journeys]))
            if not direct_calls and not direct_titles and not held.cells:
                self.logger.info("no play for %s: %s", name, plan.reason or f"the plan is {plan.plan}")
                continue
            self.logger.info(
                "playing %d call(s) and %d journey(s) of %s", len(direct_calls), len(direct_titles), name, extra={"activity": True}
            )
            play = self.call(
                replay, name, direct_calls, target.lease, out_dir, direct_titles, self.ctx.spec_dir, direct=plan.direct, cells=held.cells
            )
            played = True
            exits[name] = play.exit_code
            self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
            if play.exit_code == ENVIRONMENT_EXIT:
                question = gate(f"ostler book run {label}", play.output)
                return Continue(play, self.operator, question=question, state="play", value=work)
            if play.exit_code:
                return self._red(work, f"ostler book run {label}", play.output, [f"{name}: {title}" for title in play.timeouts])
            calling = self.call(play_dependents, name, plan.dependents, target.lease, out_dir, list(services), self.ctx.spec_dir)
            if calling.owed:
                plans[-1] = plan = plan.model_copy(update={"owed_reasons": [*plan.owed_reasons, *calling.owed], "owed": owed_summary([*plan.owed_reasons, *calling.owed])})
            if calling.exit_code:
                return self._red(work, f"the books that reach {label}", calling.output, list(calling.timeouts))
        self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
        total = sum(plan.changed for plan in plans if OUTSIDE_SYSTEM not in plan.reason)
        owed_reasons = [f"- `{plan.service}`: {plan.owed}" for plan in plans if plan.owed and OUTSIDE_SYSTEM not in plan.reason]
        if not played and (owed_reasons or total):
            text = unnarrowed_text(owed_reasons) if owed_reasons else unselected_text(total, plans)
            return self._end(work, "refix", [gate("the story's plays", text)])
        ready = work.facing([]).told("")
        if checked.closed:
            return Continue(None, self.stamp, work=ready)
        return Continue(None, self.check, work=ready, change_read=list(dict.fromkeys(plan.read for plan in plans if plan.read)))

    @churn_detector(max=2)
    def check(self, work: Work, change_read: list[str] | None = None) -> Continue | Done:
        """Run one fresh turn that checks the story and leaves a failing test for each defect, then prove those tests on the builder's code."""
        criteria = self._criteria()
        reds = self._base_reds()
        flags = self.call(read_flag_differences, self.ctx.spec_dir).differences
        services = list(self.output(covered_services).services)
        target = self.output(stack_target)
        spec = Path(self.ctx.spec_dir)
        carry = {"change_read": change_read}
        if parked := self._hold_or_ensure(work, "check", carry):
            return parked
        change = self.call(resolve_review_target, self.ctx.story_id, self.ctx.story_path, self.ctx.spec_dir, self.ctx.story_slug)
        self.call(open_check, self.ctx.spec_dir, criteria)
        if not (work.problems or work.note):
            self.reset_session(self._session)
        self.logger.info("checking %d criteria of %s", len(criteria), self.ctx.story_slug, extra={"activity": True})
        turn = role.turn(self, "qa-check", returns=QaCheckResult)
        try:
            with scoped_envs(target.env):
                result: QaCheckResult = self.agent(
                    turn.prompt, returns=turn.returns, **owner_options(self._session, turn_seconds(self.turn_minutes), self._dirs()),
                    args=turn.args | self._check_args() | {
                        "flag_differences": [flag.model_dump() for flag in flags],
                        "written_decisions": self.call(written_decisions, self.ctx.story_id),
                        "repos": [repo.model_dump() for repo in change.repos],
                        "change_read": change_read or [], "qa_plan": str(spec / PLAN_FILE),
                        "play_reports": str(spec / BOOK_OUT), "lease": target.lease,
                        "report": "\n\n".join(work.problems), "operator_context": work.note,
                    },
                )
        except AgentTimeout as exc:
            return Continue(None, self.operator, question=cut_notes("The check", exc), state="check", value=work, carry=carry)
        if result.blocked:
            return Continue(result, self.operator, question=result.notes, state="check", value=work, carry=carry)
        if gaps := review_gaps(result, len(criteria), len(reds), len(flags)):
            return Continue(result, self.check, work=work.facing([gate("the check", gaps)]), **carry)
        result = without_generated(result, change.repos)
        with scoped_envs(target.env):
            proof = self.call(prove_tests, self.ctx.spec_dir, result, services, self.ctx.story_slug, self.ctx.story_id, self._preexisting())
        if proof.refused:
            return Continue(result, self.check, work=work.facing([gate("the check", proof.refused)]), **carry)
        if result.conflicts:
            self.call(tell_conflicts, str(self.run_dir), self.ctx.story_slug, result.conflicts)
        self.call(write_qa_review, self.ctx.spec_dir, criteria, result.verdicts, reds, result.base_verdicts, flags, result.flag_verdicts)
        if unshown := unshown_text(judged_findings(result, criteria, reds, flags, self.ctx.story_path), proof.record.defects):
            return Continue(result, self.operator, question=gate("the check", unshown), state="check", value=work.facing([]), carry=carry, mode="operator")
        self.call(close_check, self.ctx.spec_dir)
        if proof.record.defects:
            return self._end(work, "refix", cases=[defect_case(work, defect) for defect in proof.record.defects])
        return Continue(None, self.stamp, work=work.facing([]))

    def stamp(self, work: Work) -> Continue | Done:
        """Record the commit each book was judged at, commit the books, and pass."""
        stamped = self.call(
            stamp_books_verified, self.output(covered_services).services, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id
        )
        if stamped.exit_code:
            return self._end(work, "refix", [gate("ostler book verified", stamped.output)])
        if refused := self._commit():
            return self._end(work, "refix", [gate("the book commit", refused)])
        return self._end(work, "passed")

    def _commit(self) -> str:
        """Commit what the run wrote to the books, and return the refusal, if any."""
        landed = self.call(
            commit_service_book,
            self.output(covered_services).services,
            self.ctx.story_slug,
            self.ctx.story_id,
            self._epic(),
            self._preexisting(),
        )
        if landed.refused:
            self.logger.warning("the book commit was refused: %s", landed.refused)
        return landed.refused


__all__ = ["Qa"]
