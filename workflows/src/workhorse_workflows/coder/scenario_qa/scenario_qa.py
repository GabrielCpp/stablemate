"""One QA owner selects, runs, debugs and records a story's QA, and the run checks it."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Literal

from workhorse.pyflow import AgentTimeout, Continue, Done, dry_run

from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.scenario_qa.run import (
    LIVE_RUNBOOK_FILE,
    QA_SCRATCH_DIRNAME,
    check_sentinel_ids,
    clear_qa_evidence,
    detect_regression_suites,
    ensure_stack,
    flush_root_screenshots,
    hold_copy,
    lint_live_runbook,
    lint_qa_plan,
    run_qa_plan,
    run_regression_suite,
    stack_target,
    unlived,
    verify_qa_evidence,
)
from workhorse_workflows.coder.scenario_qa.report import (
    book_failure,
    environment_failure,
    failed_scenarios_arg,
    gate_text,
    overran_scenarios,
    overrun_failure,
    product_findings,
    qa_only_arg,
    refix_findings,
    regression_text,
    stack_failures,
    unclassified_failure,
    unfinished_run,
    unproved_findings,
)
from workhorse_workflows.coder.scenario_qa.side import run_sides
from workhorse_workflows.coder.role import role
from workhorse_workflows.coder.role.turn_limit import cut_notes
from workhorse_workflows.coder.dev.plan import plan_summary, resolve_impl_context
from workhorse_workflows.coder.proof.proof import Proof
from workhorse_workflows.kit.qa.support import QA_PLAN_FILE
from workhorse_workflows.coder.dev.service import resolve_check_set
from workhorse_workflows.coder.dev.result_check import check_feedback
from workhorse_workflows.coder.scenario_qa.value import QaFinding, QaOwnerResult, QaPlanRun
from workhorse_workflows.coder.work_item.story import stamp_specs, sync_story_fixtures
from workhorse_workflows.coder.run_branch.story_commit import check_repos_clean, commit_leftovers
from workhorse_workflows.coder.run_branch.leftover import snapshot_worktree_state
from workhorse_workflows.coder.work_item import Outcome, Work, defect
from workhorse_workflows.kit import book_args
from workhorse_workflows.kit.leased_env import scoped_envs


@dry_run(work={"item": {"id": "dry-run-story", "kind": "story", "payload": {"epic": "dry-run-epic"}}})
class ScenarioQa(Proof):
    """Prove one work item by scenario QA on its local stack, and gate what the owner claims."""

    LABEL_PREFIX = "qa"

    def start(self) -> Continue:
        """Record what was dirty, clear the last run's evidence, decode what the story touched, and check its stack."""
        self.call(snapshot_worktree_state)
        self.call(clear_qa_evidence, self.ctx.spec_dir)
        self.call(resolve_impl_context, self.ctx.spec_dir)
        target = self.call(
            stack_target, self.ctx.story_slug, self._lease(), services=list(self.ctx.story_services)
        )
        stack = self.call(ensure_stack, near=target.near, lease=target.lease)
        return Continue(target, self.write, work=self.work.facing(stack_failures(stack)))

    def _owner_args(self) -> dict[str, Any]:
        """What the owner reads about its story, its plan and the tools it may drive."""
        impl = self.output(resolve_impl_context)
        reach = self.call(
            resolve_check_set,
            tuple(impl.dispatch_list),
            self.ctx.story_slug,
            self.ctx.story_id,
        )
        spec_dir = self.ctx.spec_dir
        return {
            "story_path": self.ctx.story_path,
            "spec_dir": spec_dir,
            "story_slug": self.ctx.story_slug,
            "story_id": self.ctx.story_id,
            "epic": self._epic(),
            "qa_dir": self.ctx.qa_dir,
            "qa_scratch_dir": QA_SCRATCH_DIRNAME,
            **book_args(self.repo_dir),
            "target_env": self.target_env,
            "runtime_python": sys.executable,
            "verification_setup": impl.verification_setup,
            "fixtures": [f.model_dump() for f in impl.fixtures],
            "shared_packages": list(dict.fromkeys([*impl.shared_packages, *reach.shared])),
            "qa_run_plan": [r.model_dump() for r in impl.qa_run_plan],
            "plan_services": self.call(plan_summary, spec_dir).text,
            "qa_only_scenarios": qa_only_arg(spec_dir),
            "standing_plan": self._standing_plan(),
            "criteria": self._criteria(),
            "lease": self.output(stack_target).lease,
        }

    def _standing_plan(self) -> bool:
        """Does a `qa_plan.py` already stand that lints?"""
        spec_dir = self.ctx.spec_dir
        if not spec_dir or not (Path(spec_dir) / QA_PLAN_FILE).is_file():
            return False
        return self.call(lint_qa_plan, spec_dir).status == "passed"

    @churn_detector(max=3)
    def write(self, work: Work, failed_scenarios: list[dict[str, Any]] | None = None) -> Continue:
        """Run the owner turn: it selects, runs, debugs and records the story's QA."""
        self.logger.info("owning QA for %s", self.ctx.story_slug, extra={"activity": True})
        turn = role.turn(self, "qa-story", returns=QaOwnerResult)
        self.call(hold_copy, lease=self.output(stack_target).lease)
        try:
            with scoped_envs(self.output(stack_target).env):
                result: QaOwnerResult = self.agent(
                    turn.prompt,
                    **self._turn_kwargs(
                        turn,
                        self._owner_args()
                        | {
                            "report": "\n\n".join(work.problems),
                            "operator_context": work.note,
                            "failed_scenarios": failed_scenarios or [],
                        },
                    ),
                )
        except AgentTimeout as exc:
            return Continue(None, self.operator, question=cut_notes("The QA turn", exc), state="write", value=work)
        self.call(stamp_specs, self.ctx.story_id)
        self.call(sync_story_fixtures, self.ctx.story_id)
        if result.status == "blocked":
            return Continue(result, self.operator, question=result.notes, state="write", value=work)
        if result.live:
            self.logger.warning(
                "QA of %s leaves %d live check(s) on %s to a person: %s",
                self.ctx.story_slug,
                len(result.live),
                self.target_env,
                "; ".join(result.live),
            )
        return Continue(
            result,
            self.run,
            work=work.facing([]),
            findings=[f.model_dump() for f in result.findings],
            live=result.live,
        )

    def run(
        self, work: Work, findings: list[dict[str, Any]] | None = None, live: list[str] | None = None
    ) -> Continue | Done:
        """Run the plan the owner left, gate what it claims, and send what failed back."""
        found = [QaFinding.model_validate(f) for f in findings or []]
        if live and not (Path(self.ctx.spec_dir) / QA_PLAN_FILE).is_file():
            return self._live_only(work, live)
        failures = self._preflight() or self._plan_failures() or self._live_failures(live or [])
        if failures:
            return Continue(None, self.write, work=work.facing(failures))
        self.logger.info("running the QA plan", extra={"activity": True})
        target = self.output(stack_target)
        self.call(hold_copy, lease=target.lease)
        run = self.call(run_qa_plan, self.ctx.spec_dir, near=target.near, lease=target.lease)
        self.call(stamp_specs, self.ctx.story_id)
        carry = {"findings": findings, "live": live}
        if run.status == "failed":
            return self._red(work, run, found, carry)
        if run.status != "passed":
            failures = [unfinished_run(run)]
        elif found:
            failures = [unproved_findings(found)]
        else:
            failures = self._pass_failures(run)
        if not failures:
            self.logger.info("QA passed for %s", self.ctx.story_slug)
            return self._done(work, "passed")
        return Continue(run, self.write, work=work.facing(failures))

    def _preflight(self) -> list[str]:
        """The QA stack, as failures the owner repairs."""
        target = self.output(stack_target)
        stack = self.call(ensure_stack, near=target.near, lease=target.lease)
        return stack_failures(stack)

    def _plan_failures(self) -> list[str]:
        """The plan's lint."""
        lint = self.call(lint_qa_plan, self.ctx.spec_dir)
        if lint.status != "passed":
            return [gate_text("qa_plan.py lint", lint.notes)]
        return []

    def _live_only(self, work: Work, live: list[str]) -> Continue | Done:
        """Pass a story with no scenario plan when its runbook proves every criterion it owes."""
        owed = list(range(1, len(self._criteria()) + 1))
        gaps = unlived(live, owed, [])
        failures = self._live_failures(live) or ([gate_text("the live checks", "\n".join(gaps))] if gaps else [])
        if failures:
            return Continue(None, self.write, work=work.facing(failures))
        self.logger.info("every owed criterion is a live check in %s", LIVE_RUNBOOK_FILE)
        return self._done(work, "passed")

    def _live_failures(self, live: list[str]) -> list[str]:
        """The live claims' runbook, which must stand in plan-qa form."""
        if not live:
            return []
        lint = self.call(lint_live_runbook, self.ctx.spec_dir, live, self.target_env)
        return [gate_text("the live-check runbook", lint.notes)] if lint.status != "passed" else []

    def _pass_failures(self, run: QaPlanRun) -> list[str]:
        """The gates a passed run must also clear before the story is believed."""
        return self._evidence_failures(run) or self._standing_failures()

    def _evidence_failures(self, run: QaPlanRun) -> list[str]:
        """The evidence gate, which reads every scenario's recording."""
        evidence = self.call(verify_qa_evidence, self.ctx.spec_dir, run.status, run.notes)
        if evidence.status != "passed":
            return [gate_text("the QA evidence", evidence.notes)]
        return []

    def _standing_failures(self) -> list[str]:
        """The gates a passed run clears whether it ran the whole plan or part of it."""
        note = self.call(check_feedback, str(self.run_dir))
        if note.present:
            return [gate_text("operator feedback", note.content)]
        suites = self.call(detect_regression_suites, self.ctx.spec_dir)
        if suites.suites:
            regression = self.call(
                run_regression_suite,
                self.ctx.spec_dir,
                self.ctx.qa_dir,
                [s.model_dump() for s in suites.suites],
            )
            if regression.status not in {"passed", "skipped"}:
                return [regression_text(regression)]
        self.call(flush_root_screenshots, self.ctx.spec_dir)
        sentinels = self.call(check_sentinel_ids, self.ctx.story_slug, story_id=self.ctx.story_id)
        if sentinels.status != "passed":
            return [gate_text("sentinel ids", sentinels.notes)]
        return []

    def _red(
        self, work: Work, run: QaPlanRun, found: list[QaFinding], carry: dict[str, Any]
    ) -> Continue | Done:
        """Send each failed scenario to the owner of the side ostler gives it."""
        if overran := overran_scenarios(run):
            return Continue(
                run, self.operator, question=overrun_failure(run, overran), state="run", value=work, carry=carry
            )
        sides = run_sides(run)
        if sides.environment:
            self.logger.info("QA stopped on its environment in %s", self.ctx.story_slug)
            return Continue(
                run,
                self.operator,
                question=environment_failure(run, sides.environment),
                state="run",
                value=work,
                carry=carry,
            )
        product = product_findings(sides.product)
        if found or product:
            return self._failed(work, run, [*found, *product])
        failures = [book_failure(sides.book)] if sides.book else []
        unattributed = [s.id for s in sides.unattributed]
        if unattributed or not sides.book:
            failures.append(unclassified_failure(run, unattributed))
        ids = sorted([s.id for s in sides.book] + unattributed)
        failed = failed_scenarios_arg(self.ctx.spec_dir, ids)
        return Continue(run, self.write, work=work.facing(failures), failed_scenarios=failed)

    def _failed(self, work: Work, run: QaPlanRun, found: list[QaFinding]) -> Done:
        """A failed run with its findings: the dev owner's to fix, or the tracker's in dev."""
        if self.target_env == "dev":
            self.logger.info("QA failed for %s in dev, reported", self.ctx.story_slug)
            return self._done(work, "passed")
        self.logger.info("QA found product defects in %s", self.ctx.story_slug)
        return self._done(work, "refix", refix_findings(found, self.ctx.qa_dir, run.notes))

    def _done(self, work: Work, status: Literal["passed", "refix"], found: list[QaFinding] | None = None) -> Done:
        self._retire(status)
        state = self.call(check_repos_clean, self.ctx.story_slug, self.ctx.spec_dir, self._preexisting())
        if not state.clean:
            self.call(
                commit_leftovers,
                self._epic(),
                self.ctx.story_slug,
                self.ctx.spec_dir,
                state.dirty,
                story_id=self.ctx.story_id,
            )
        defects = [defect(work, f.target, f.issue, f.repair) for f in found or []]
        return Done(Outcome(status=status, defects=defects))


__all__ = ["ScenarioQa"]
