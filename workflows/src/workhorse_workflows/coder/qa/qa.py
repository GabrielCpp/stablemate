"""One seat brings a story's service books up to its claims, and the run plays them against the story's code."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, ClassVar, Literal

from pydantic import PositiveInt
from workhorse.pyflow import AgentTimeout, Continue, Done, Workflow, WorkflowFailed, dry_run

from workhorse_workflows.coder.qa.apps import module_name, service_app, service_apps, unproven_changes
from workhorse_workflows.coder.qa.base import REVIEW_FILE, added_journeys, criterion_label, judged_criteria, last_red_plays, play_base, read_base_play, write_qa_review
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
from workhorse_workflows.coder.qa.replay import replay
from workhorse_workflows.coder.qa.reports import gate, left_red_text, overran_again_text, overran_text, reopened_text, reported_red, uncovered_text, unnarrowed_text, unproven_text, unselected_text
from workhorse_workflows.coder.qa.review import judged_findings, review_gaps
from workhorse_workflows.coder.qa.strays import stray_edits
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.review.nodes import written_decisions
from workhorse_workflows.coder.role import role
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.role.turn_limit import TURN_MINUTES, cut_notes, owner_options, turn_seconds
from workhorse_workflows.coder.dev.plan import resolve_impl_context
from workhorse_workflows.coder.qa.value import BaseRed, BookDecisions, BookPlan, QaFinding, QaOwnerResult, QaReviewResult
from workhorse_workflows.coder.qa.stack import ensure_stack, hold_copy, release_copy, stack_target
from workhorse_workflows.coder.run_branch.leftover import snapshot_worktree_state
from workhorse_workflows.coder.work_item import Outcome, Work, case, epic_of, labels_of, story_folder, story_of
from workhorse_workflows.coder.work_item.story import prepare_story, story_criteria
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.kit import book_args, find_book_package
from workhorse_workflows.kit.leased_env import scoped_envs
from workhorse_workflows.kit.qa.runner import copy_lease
COVERAGE_FILE = "qa-coverage.md"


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
        return f"qa:{self.ctx.story_slug}"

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

    def _retire(self, status: Literal["passed", "refix"]) -> None:
        """Release the stack copy, and end the owner's session unless the developer takes the cases."""
        self._release()
        if status != "refix":
            self.reset_session(self._session)

    def _owner_options(self, session: str = "") -> dict[str, Any]:
        return owner_options(session or self._session, turn_seconds(self.turn_minutes), self._dirs())

    def _turn_kwargs(self, turn: Any, args: dict[str, Any]) -> dict[str, Any]:
        return {"returns": turn.returns, **self._owner_options(), "args": turn.args | args}

    def operator(
        self, question: str, state: str, value: Work, carry: dict[str, Any] | None = None,
        mode: Literal["auto", "human", "operator"] = "auto",
    ) -> Continue:
        """Ask through resolve, then enter the state again with the answer as the work's note."""
        answer = self.handoff(Resolve, ask=value.told(question), operator_mode=mode)
        return Continue(None, getattr(self, state), work=value.told(answer), **(carry or {}))

    def start(self, work: Work | None = None) -> Continue | Done:
        """Find the story's covered services, bring a stack copy up for them, and play the old books once. A pass after a repair replays the cases the first pass wrote. A story that changed product files no book covers goes to the operator, never past the proof."""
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
        if self._list_closed():
            return Continue(stack, self.play, work=work, findings=[], unreached=[])
        return Continue(stack, self.write, work=work)

    def _owner_args(self) -> dict[str, Any]:
        """What the seat reads about its story and the services it brings up."""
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
            "list_closed": self._list_closed(),
        }

    def _list_closed(self) -> bool:
        judged = self.call(judged_criteria, self.ctx.spec_dir).criteria
        return bool(judged) and judged == [criterion_label(n, text) for n, text in enumerate(self._criteria(), 1)]

    def _base_reds(self) -> list[BaseRed]:
        """The plays of the books as they stood at story start that the story's app failed."""
        return self.call(read_base_play, self.ctx.spec_dir).reds

    @churn_detector(max=3)
    def write(self, work: Work, overran: list[str] | None = None) -> Continue:
        """Run the seat turn: it brings the books up to the story. `overran` holds the journeys already sent back to it for outliving their own limit."""
        self.logger.info("bringing the book up to %s", self.ctx.story_slug, extra={"activity": True})
        turn = role.turn(self, "qa-book", returns=QaOwnerResult)
        try:
            with scoped_envs(self.output(stack_target).env):
                result: QaOwnerResult = self.agent(
                    turn.prompt,
                    **self._turn_kwargs(turn, self._owner_args() | {"report": "\n\n".join(work.problems), "operator_context": work.note}),
                )
        except AgentTimeout as exc:
            return Continue(None, self.operator, question=cut_notes("The book turn", exc), state="write", value=work)
        if result.status == "blocked":
            return Continue(result, self.operator, question=result.notes, state="write", value=work)
        if result.status == "findings" and not result.findings:
            text = gate("the seat's findings", "The turn reported `findings` and listed none. List each claim the app does not meet.")
            return Continue(result, self.write, work=work.facing([text]), overran=overran)
        if not (Path(self.ctx.spec_dir) / COVERAGE_FILE).is_file():
            text = gate("the coverage plan", f"`{COVERAGE_FILE}` is missing from the spec dir. Walk the behaviour model and write it.")
            return Continue(result, self.write, work=work.facing([text]), overran=overran)
        if strays := self._strays():
            return Continue(result, self.write, work=work.facing([gate("the files the turn left", strays)]), overran=overran)
        return Continue(
            result,
            self.play,
            work=work.facing([]),
            findings=[f.model_dump() for f in result.findings],
            unreached=list(result.unreached),
            overran=overran or [],
        )

    def play(self, work: Work, findings: list[dict[str, Any]], unreached: list[str], overran: list[str] | None = None) -> Continue:
        """Check every covered service's book before any play, then for each let `ostler book affected` select what to play from the story's diff, play it, and send what failed to the seat or the operator, then hand a green pass, or a red one whose defect the seat reported, to the judge. A journey that outlives its own limit goes to the seat the first time and to the operator the next, and an operator's answer starts that count again."""
        services = self.output(covered_services).services
        target = self.output(stack_target)
        out_dir = str(Path(self.ctx.spec_dir) / BOOK_OUT)
        plans: list[BookPlan] = []
        decided: list[BookDecisions] = []
        exits: dict[str, int] = {}
        played = False
        late = overran or []
        carry = {"findings": findings, "unreached": unreached}
        if parked := self._hold_or_ensure(work, "play", carry | {"overran": late}):
            return parked
        if self._list_closed() and (new := self.call(added_journeys, list(services)).paths):
            return Continue(None, self.write, work=work.facing([gate("the closed list", reopened_text(new))]), overran=late)
        packages = {name: sa.package if (sa := service_app(self.repo_dir, self.workspace, name)) else find_book_package(self.repo_dir) for name in services}
        labels = {name: module_name(package, name) for name, package in packages.items()}
        checks = {name: self.call(book_check, name, story="" if findings else self.ctx.story_id or self.ctx.story_slug) for name in services}
        if red := [gate(f"ostler book check {labels[name]}", checked.output) for name, checked in checks.items() if checked.exit_code]:
            if self._list_closed() and (left := self.call(last_red_plays, self.ctx.spec_dir).reds):
                red.append(gate("the last play of these books", left_red_text(left, str(Path(self.ctx.spec_dir) / REVIEW_FILE))))
            return Continue(None, self.write, work=work.facing(red), overran=late)
        for name, label in labels.items():
            held = self.call(book_decisions, name, self.ctx.spec_dir, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id)
            decided.append(held)
            if held.gaps:
                self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
                return Continue(held, self.write, work=work.facing([gate(f"ostler book missing {label}", gaps_text(held))]), overran=late)
            plan = self.call(book_plan, name, self.ctx.spec_dir, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id)
            plans.append(plan)
            if plan.exit_code == AFFECTED_USAGE_EXIT:
                self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
                return Continue(plan, self.write, work=work.facing([gate(f"ostler book affected {label}", plan.output)]), overran=late)
            if plan.uncovered:
                self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
                text = gate(f"ostler book affected {label}", uncovered_text(name, plan))
                return Continue(plan, self.write, work=work.facing([text]), overran=late)
            scope = self.call(book_scope, name, self._preexisting())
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
                return Continue(play, self.operator, question=question, state="play", value=work, carry=carry)
            if play.exit_code and not reported_red(play, findings):
                stopped = [f"{name}: {title}" for title in play.timeouts]
                again = [title for title in stopped if title in late]
                if again:
                    question = gate(f"ostler book run {label}", overran_again_text(again, play.output))
                    return Continue(play, self.operator, question=question, state="write", value=work)
                text = gate(f"ostler book run {label}", overran_text(stopped, play.output))
                return Continue(play, self.write, work=work.facing([text]), overran=[*late, *stopped])
            calling = self.call(play_dependents, name, plan.dependents, target.lease, out_dir, list(services), self.ctx.spec_dir)
            if calling.owed:
                plans[-1] = plan = plan.model_copy(update={"owed_reasons": [*plan.owed_reasons, *calling.owed], "owed": owed_summary([*plan.owed_reasons, *calling.owed])})
            if calling.exit_code and not reported_red(calling, findings):
                again = [title for title in calling.timeouts if title in late]
                if again:
                    question = gate(f"the books that reach {label}", overran_again_text(again, calling.output))
                    return Continue(calling, self.operator, question=question, state="write", value=work)
                text = gate(f"the books that reach {label}", overran_text(calling.timeouts, calling.output))
                return Continue(calling, self.write, work=work.facing([text]), overran=[*late, *calling.timeouts])
        self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
        total = sum(plan.changed for plan in plans if OUTSIDE_SYSTEM not in plan.reason)
        owed_reasons = [f"- `{plan.service}`: {plan.owed}" for plan in plans if plan.owed and OUTSIDE_SYSTEM not in plan.reason]
        if not played and owed_reasons:
            return Continue(None, self.write, work=work.facing([gate("the story's plays", unnarrowed_text(owed_reasons))]), overran=late)
        if not played and total:
            return Continue(None, self.write, work=work.facing([gate("the story's plays", unselected_text(total, plans))]), overran=late)
        change_read = list(dict.fromkeys(plan.read for plan in plans if plan.read))
        return Continue(
            None, self.judge, work=work.facing([]), findings=findings, unreached=unreached, change_read=change_read
        )

    @churn_detector(max=2)
    def judge(
        self, work: Work, findings: list[dict[str, Any]], unreached: list[str], change_read: list[str]
    ) -> Continue | Done:
        """Run one fresh turn that gives each acceptance criterion a verdict by the plays, the tests and the recorded evidence."""
        criteria = self._criteria()
        reds = self._base_reds()
        flags = self.call(read_flag_differences, self.ctx.spec_dir).differences
        seat = [QaFinding.model_validate(f) for f in findings]
        unmet: list[QaFinding] = []
        carry = {"findings": findings, "unreached": unreached, "change_read": change_read}
        if criteria or reds or flags:
            target = self.output(stack_target)
            if parked := self._hold_or_ensure(work, "judge", carry):
                return parked
            review = f"qa-review:{self.ctx.story_slug}"
            if not work.problems:
                self.reset_session(review)
            self.logger.info("reviewing %d criteria of %s", len(criteria), self.ctx.story_slug, extra={"activity": True})
            turn = role.turn(self, "qa-review", returns=QaReviewResult)
            spec = Path(self.ctx.spec_dir)
            try:
                with scoped_envs(target.env):
                    result: QaReviewResult = self.agent(
                        turn.prompt, returns=turn.returns, **self._owner_options(review),
                        args=turn.args | self._owner_args() | {
                            "flag_differences": [flag.model_dump() for flag in flags], "unreached": unreached,
                            "written_decisions": self.call(written_decisions, self.ctx.story_id),
                            "change_read": change_read, "qa_plan": str(spec / PLAN_FILE),
                            "play_reports": str(spec / BOOK_OUT), "lease": target.lease,
                            "report": "\n\n".join(work.problems), "operator_context": work.note,
                        },
                    )
            except AgentTimeout as exc:
                return Continue(
                    None, self.operator, question=cut_notes("The end review", exc), state="judge", value=work, carry=carry
                )
            gaps = review_gaps(result, len(criteria), len(reds), len(flags)) or self._strays()
            if gaps:
                return Continue(result, self.judge, work=work.facing([gate("the end review", gaps)]), **carry)
            unmet = judged_findings(result, criteria, reds, flags, self.ctx.story_path)
            if result.conflicts:
                self.call(tell_conflicts, str(self.run_dir), self.ctx.story_slug, result.conflicts)
            self.call(
                write_qa_review, self.ctx.spec_dir, criteria, result.verdicts, reds, result.base_verdicts, flags, result.flag_verdicts
            )
        found = [*seat, *unmet]
        if not found:
            return Continue(None, self.stamp, work=work.facing([]))
        refused = self._commit()
        if refused:
            return Continue(None, self.write, work=work.facing([gate("the book commit", refused)]))
        self._retire("refix")
        return Done(Outcome(status="refix", cases=[case(work, f.target, f.issue) for f in found]))

    def stamp(self, work: Work) -> Continue | Done:
        """Record the commit each book was judged at, commit the books, and pass."""
        stamped = self.call(
            stamp_books_verified, self.output(covered_services).services, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id
        )
        if stamped.exit_code:
            return Continue(stamped, self.write, work=work.facing([gate("ostler book verified", stamped.output)]))
        refused = self._commit()
        if refused:
            return Continue(None, self.write, work=work.facing([gate("the book commit", refused)]))
        self._retire("passed")
        return Done(Outcome(status="passed"))

    def _strays(self) -> str:
        """The refusal the book commit would give for the paths the last turn left, or empty."""
        return self.call(stray_edits, self.output(covered_services).services, self._preexisting()).refused

    def _commit(self) -> str:
        """Commit what the seat wrote to the books, and return the refusal, if any."""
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
