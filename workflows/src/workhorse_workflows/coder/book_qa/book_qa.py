"""One seat brings a story's service books up to its claims, and the run plays them against the story's code."""
from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar

from workhorse.pyflow import AgentTimeout, Continue, Done, dry_run

from workhorse_workflows.coder.book_qa.apps import module_name, service_app
from workhorse_workflows.coder.book_qa.base import play_base, read_base_play, write_qa_review
from workhorse_workflows.coder.book_qa.decisions import book_decisions, gaps_text, read_flag_differences
from workhorse_workflows.coder.book_qa.dependents import play_dependents
from workhorse_workflows.coder.book_qa.nodes import (
    AFFECTED_USAGE_EXIT,
    BOOK_OUT,
    OUTSIDE_SYSTEM,
    PLAN_FILE,
    book_check,
    book_plan,
    book_run,
    book_scope,
    commit_service_book,
    covered_services,
    owed_summary,
    stamp_books_verified,
    story_base_of,
    write_qa_plan,
)
from workhorse_workflows.coder.book_qa.reports import gate, uncovered_text, unnarrowed_text, unselected_text
from workhorse_workflows.coder.book_qa.review import (
    flag_findings,
    regression_findings,
    review_gaps,
    unmet_findings,
)
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.qa.qa_workflow import QaWorkflow
from workhorse_workflows.coder.role import role as roles
from workhorse_workflows.coder.role.turn_limit import cut_notes
from workhorse_workflows.coder.shared.plan import resolve_impl_context
from workhorse_workflows.coder.shared.schemas.book_qa import (
    BaseRed,
    BookDecisions,
    BookPlan,
    BookQaOwnerResult,
    QaReviewResult,
)
from workhorse_workflows.coder.shared.schemas.qa import QaFinding
from workhorse_workflows.coder.shared.stack import ensure_stack, hold_copy, stack_target
from workhorse_workflows.coder.shared.worktree import snapshot_worktree_state
from workhorse_workflows.coder.work_item import Outcome, Work, defect
from workhorse_workflows.kit import book_args, find_book_package
from workhorse_workflows.kit.leased_env import scoped_envs

ENVIRONMENT_EXIT = 3

COVERAGE_FILE = "qa-coverage.md"


@dry_run(work={"item": {"id": "dry-run-story", "kind": "story", "payload": {"epic": "dry-run-epic"}}})
class BookQa(QaWorkflow):
    """Prove one work item by a run of the executable book of each service it touches."""

    LABEL_PREFIX: ClassVar[str] = "book-qa"

    play_minutes: int = 15

    def start(self, work: Work | None = None) -> Continue | Done:
        """Find the story's covered services, bring a stack copy up for them, and play the old books once."""
        work = work or self.work
        covered = self.call(
            covered_services, self.ctx.story_services, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id
        )
        if not covered.services:
            self.logger.info("no service of %s has an executable book", self.ctx.story_slug)
            return Done(Outcome(status="passed"))
        self.call(snapshot_worktree_state)
        self.call(resolve_impl_context, self.ctx.spec_dir)
        self.call(
            story_base_of,
            story_slug=self.ctx.story_slug,
            story_id=self.ctx.story_id,
            services=covered.services,
        )
        target = self.call(stack_target, self.ctx.story_slug, self._lease(), services=list(covered.services))
        stack = self.call(ensure_stack, near=target.near, lease=target.lease)
        if stack.ready == "no":
            question = gate("the QA stack", f"The stack did not come up at step `{stack.failed_step}`.\n\n{stack.notes}")
            return Continue(stack, self.operator, question=question, state="start", value=work)
        self.call(
            play_base,
            list(covered.services),
            target.lease,
            self.ctx.spec_dir,
            self.play_minutes,
            story_slug=self.ctx.story_slug,
            story_id=self.ctx.story_id,
        )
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
            "service_apps": self._service_apps(),
            "base_reds": [red.model_dump() for red in self._base_reds()],
            "criteria": self._criteria(),
        }

    def _base_reds(self) -> list[BaseRed]:
        """The plays of the books as they stood at story start that the story's app failed."""
        return self.call(read_base_play, self.ctx.spec_dir).reds

    def _service_apps(self) -> list[dict[str, str]]:
        """The module, code checkout and story base of each covered service."""
        bases = self.output(story_base_of).bases
        found: list[dict[str, str]] = []
        for name in self.output(covered_services).services:
            sa = service_app(self.repo_dir, self.workspace, name)
            if sa is not None:
                found.append({"name": name, "module": module_name(sa.package, name), "app": str(sa.app), "base": bases.get(name, "")})
        return found

    @churn_detector(max=3)
    def write(self, work: Work) -> Continue:
        """Run the seat turn: it brings the books up to the story."""
        self.logger.info("bringing the book up to %s", self.ctx.story_slug, extra={"activity": True})
        turn = roles.turn(self, "qa-book", returns=BookQaOwnerResult)
        try:
            with scoped_envs(self.output(stack_target).env):
                result: BookQaOwnerResult = self.agent(
                    turn.prompt,
                    **self._turn_kwargs(turn, self._owner_args() | {"report": "\n\n".join(work.problems), "operator_context": work.note}),
                )
        except AgentTimeout as exc:
            return Continue(None, self.operator, question=cut_notes("The book turn", exc), state="write", value=work)
        if result.status == "blocked":
            return Continue(result, self.operator, question=result.notes, state="write", value=work)
        if result.status == "findings" and not result.findings:
            text = gate("the seat's findings", "The turn reported `findings` and listed none. List each claim the app does not meet.")
            return Continue(result, self.write, work=work.facing([text]))
        if not (Path(self.ctx.spec_dir) / COVERAGE_FILE).is_file():
            text = gate("the coverage plan", f"`{COVERAGE_FILE}` is missing from the spec dir. Walk the behaviour model and write it.")
            return Continue(result, self.write, work=work.facing([text]))
        return Continue(
            result,
            self.play,
            work=work.facing([]),
            findings=[f.model_dump() for f in result.findings],
            unreached=list(result.unreached),
        )

    def play(self, work: Work, findings: list[dict[str, Any]], unreached: list[str]) -> Continue:
        """Check each covered service's book, let `ostler book affected` select what to play from the story's diff, play it, and send what failed to the seat or the operator, then hand a green pass to the judge."""
        services = self.output(covered_services).services
        target = self.output(stack_target)
        self.call(hold_copy, lease=target.lease)
        out_dir = str(Path(self.ctx.spec_dir) / BOOK_OUT)
        plans: list[BookPlan] = []
        decided: list[BookDecisions] = []
        exits: dict[str, int] = {}
        played = False
        carry = {"findings": findings, "unreached": unreached}
        for name in services:
            sa = service_app(self.repo_dir, self.workspace, name)
            label = module_name(sa.package if sa is not None else find_book_package(self.repo_dir), name)
            checked = self.call(book_check, name)
            if checked.exit_code:
                return Continue(checked, self.write, work=work.facing([gate(f"ostler book check {label}", checked.output)]))
            held = self.call(book_decisions, name, self.ctx.spec_dir, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id)
            decided.append(held)
            if held.gaps:
                self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
                return Continue(held, self.write, work=work.facing([gate(f"ostler book missing {label}", gaps_text(held))]))
            plan = self.call(book_plan, name, self.ctx.spec_dir, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id)
            plans.append(plan)
            if plan.exit_code == AFFECTED_USAGE_EXIT:
                self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
                return Continue(plan, self.write, work=work.facing([gate(f"ostler book affected {label}", plan.output)]))
            if plan.uncovered:
                self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
                text = gate(f"ostler book affected {label}", uncovered_text(name, plan))
                return Continue(plan, self.write, work=work.facing([text]))
            scope = self.call(book_scope, name, self._preexisting())
            owed = [*(plan.owed_reasons if plan.plan == "whole" else []), *([", ".join(scope.shared)] if scope.shared else [])]
            if plan.plan == "whole" and not owed:
                owed = ["the selection could not narrow the story's change"]
            if owed:
                plans[-1] = plan = plan.model_copy(update={"owed": owed_summary(owed), "owed_reasons": owed})
                self.logger.info("owed to the scheduled whole play for %s: %s", name, plan.owed)
            direct_titles, direct_calls = (plan.direct_journeys, plan.direct_only) if plan.direct else (plan.by_journey, plan.only)
            if not direct_calls and not direct_titles and not held.cells:
                self.logger.info("no play for %s: %s", name, plan.reason or f"the plan is {plan.plan}")
                continue
            self.logger.info(
                "playing %d call(s) and %d journey(s) of %s, limit %d min",
                len(direct_calls),
                len(direct_titles),
                name,
                self.play_minutes,
                extra={"activity": True},
            )
            play = self.call(
                book_run, name, direct_calls, target.lease, out_dir, self.play_minutes, direct_titles, True, direct=plan.direct, cells=held.cells
            )
            played = True
            exits[name] = play.exit_code
            if play.owed:
                plans[-1] = plan = plan.model_copy(update={"cut": play.owed})
                self.logger.warning("the play of %s was cut: %s", name, play.owed)
            self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
            if play.exit_code == ENVIRONMENT_EXIT:
                question = gate(f"ostler book run {label}", play.output)
                return Continue(play, self.operator, question=question, state="play", value=work, carry=carry)
            if play.exit_code:
                return Continue(play, self.write, work=work.facing([gate(f"ostler book run {label}", play.output)]))
            calling = self.call(play_dependents, name, plan.dependents, target.lease, out_dir, self.play_minutes, list(services), self.ctx.spec_dir)
            if calling.owed:
                plans[-1] = plan = plan.model_copy(update={"owed_reasons": [*plan.owed_reasons, *calling.owed], "owed": owed_summary([*plan.owed_reasons, *calling.owed])})
            if calling.exit_code:
                return Continue(calling, self.write, work=work.facing([gate(f"the books that reach {label}", calling.output)]))
        self.call(write_qa_plan, self.ctx.spec_dir, plans, exits, decided)
        total = sum(plan.changed for plan in plans if OUTSIDE_SYSTEM not in plan.reason)
        owed_reasons = [f"- `{plan.service}`: {plan.owed}" for plan in plans if plan.owed and OUTSIDE_SYSTEM not in plan.reason]
        if not played and owed_reasons:
            return Continue(None, self.write, work=work.facing([gate("the story's plays", unnarrowed_text(owed_reasons))]))
        if not played and total:
            return Continue(None, self.write, work=work.facing([gate("the story's plays", unselected_text(total, plans))]))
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
        if criteria or reds or flags:
            target = self.output(stack_target)
            self.call(hold_copy, lease=target.lease)
            review = f"{self.LABEL_PREFIX}-review:{self.ctx.story_slug}"
            if not work.problems:
                self.reset_session(review)
            self.logger.info("reviewing %d criteria of %s", len(criteria), self.ctx.story_slug, extra={"activity": True})
            turn = roles.turn(self, "qa-review", returns=QaReviewResult)
            spec = Path(self.ctx.spec_dir)
            try:
                with scoped_envs(target.env):
                    result: QaReviewResult = self.agent(
                        turn.prompt,
                        returns=turn.returns,
                        **self._owner_options(review),
                        args=turn.args
                        | self._owner_args()
                        | {
                            "flag_differences": [flag.model_dump() for flag in flags],
                            "unreached": unreached,
                            "change_read": change_read,
                            "qa_plan": str(spec / PLAN_FILE),
                            "play_reports": str(spec / BOOK_OUT),
                            "lease": target.lease,
                            "report": "\n\n".join(work.problems),
                            "operator_context": work.note,
                        },
                    )
            except AgentTimeout as exc:
                carry = {"findings": findings, "unreached": unreached, "change_read": change_read}
                return Continue(
                    None, self.operator, question=cut_notes("The end review", exc), state="judge", value=work, carry=carry
                )
            gaps = review_gaps(result, len(criteria), len(reds), len(flags))
            if gaps:
                return Continue(
                    result,
                    self.judge,
                    work=work.facing([gate("the end review", gaps)]),
                    findings=findings,
                    unreached=unreached,
                    change_read=change_read,
                )
            unmet = [
                *unmet_findings(result.verdicts, criteria, self.ctx.story_path),
                *regression_findings(result.base_verdicts, reds),
                *flag_findings(result.flag_verdicts, flags),
            ]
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
        return Done(Outcome(status="refix", defects=[defect(work, f.target, f.issue, f.repair) for f in found]))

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


__all__ = ["BookQa"]
