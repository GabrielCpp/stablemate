"""The run plays a story's service books against its code, and the tests its checker left."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, ClassVar, Literal

from workhorse.pyflow import Continue, Done, Workflow, WorkflowFailed, dry_run

from workhorse_workflows.coder.qa.apps import module_name, service_package, unproven_changes
from workhorse_workflows.coder.qa.asking import read_books
from workhorse_workflows.coder.qa.check import accept_tests, defect_case, hold_tests, read_check, red_test
from workhorse_workflows.coder.review.comments import record_repair
from workhorse_workflows.coder.qa.decisions import gaps_text
from workhorse_workflows.coder.qa.happy_path import happy_path, surface_plan
from workhorse_workflows.coder.qa.proof import verify_qa_proof
from workhorse_workflows.coder.qa.value import BookReadings, CheckRecord, HappyPath
from workhorse_workflows.coder.qa.nodes import (
    AFFECTED_USAGE_EXIT,
    BOOK_OUT,
    ENVIRONMENT_EXIT,
    OUTSIDE_SYSTEM,
    book_run,
    commit_service_book,
    covered_services,
    stamp_books_verified,
    story_base_of,
    write_qa_plan,
)
from workhorse_workflows.coder.qa.limit import note_overrun
from workhorse_workflows.coder.qa.reports import changed_tests_text, gate, overran_again_text, overran_text, uncovered_text, unproven_text, unwritten_text
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.qa.stack import ensure_stack, hold_copy, release_copy, stack_target
from workhorse_workflows.coder.run_branch.leftover import snapshot_worktree_state
from workhorse_workflows.coder.run_branch.story_commit import commit_leftovers
from workhorse_workflows.coder.work_item import Outcome, Work, epic_of, labels_of, story_folder, story_of
from workhorse_workflows.coder.work_item.story import prepare_story, story_criteria
from workhorse_workflows.coder.work_item.value import StoryPaths
from workhorse_workflows.kit.qa.runner import copy_lease


@dry_run(work={"item": {"id": "dry-run-story", "kind": "story", "payload": {"epic": "dry-run-epic"}}})
class Qa(Workflow):
    """Prove one work item by a run of the executable book of each service it touches."""

    work: Work
    target_env: Literal["local", "dev"] = "local"
    operator_mode: Literal["auto", "human", "operator"] = "auto"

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

    def _release(self) -> None:
        """Tear down this run's stack copy: the next pass proves changed code, so it builds a new one."""
        self.call(release_copy, self.output(stack_target))

    def _hold_or_ensure(self, work: Work, state: str, carry: dict[str, Any] | None = None) -> Continue | None:
        target = self.output(stack_target)
        if self.call(hold_copy, target):
            return None
        stack = self.call(ensure_stack, target)
        if stack.ready == "no":
            question = gate("the QA stack", f"The stack did not come up at step `{stack.failed_step}`.\n\n{stack.notes}")
            return Continue(stack, self.operator, question=question, state=state, value=work, carry=carry).because("the stack is not up: ask")
        return None

    def _end(
        self,
        work: Work,
        status: Literal["passed", "refix"],
        problems: list[str] | None = None,
        closed_cases: list[str] | None = None,
        checked: bool | None = None,
    ) -> Done:
        """End the pass: release the stack copy, commit what the pass wrote, and say what is red, what the operator answered and whether the story was reviewed."""
        self._release()
        self.call(commit_leftovers, self.ctx.story_slug, self.ctx.spec_dir, self._preexisting(), story_id=self.ctx.story_id)
        is_checked = self.call(read_check, self.ctx.spec_dir, self._criteria()).closed if checked is None else checked
        told = [gate("the operator's answer", work.note)] if status == "refix" and work.note else []
        return Done(
            Outcome(
                status=status,
                closed_cases=list(closed_cases or []),
                problems=[*(problems or []), *told],
                checked=is_checked,
            )
        ).because("the pass ends: passed, or back to dev")

    def operator(
        self, question: str, state: str, value: Work, carry: dict[str, Any] | None = None,
        mode: Literal["auto", "human", "operator"] = "auto",
    ) -> Continue:
        """Ask through resolve, then enter the state again with the answer as the work's note."""
        answer = self.handoff(Resolve, ask=value.told(question), operator_mode=mode)
        return Continue(None, getattr(self, state), work=value.told(answer), **(carry or {})).because("answered: back to the state that asked")

    def start(self, work: Work | None = None) -> Continue | Done:
        """Find the story's covered services, and bring a stack copy up for them. A story that changed product files no book covers goes to the operator, never past the proof."""
        covered = self.call(
            covered_services, self.ctx.story_services, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id
        )
        if not covered.services:
            unproven = self.call(unproven_changes, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id).paths
            if unproven and work is None:
                question = gate("the books this story needs", unproven_text(unproven))
                return Continue(covered, self.operator, question=question, state="start", value=self.work, mode="operator").because("changed files no book covers: ask")
            self.logger.info("no service of %s has an executable book, and %s", self.ctx.story_slug, "the operator accepted it" if unproven else "it changed no product file")
            return Done(Outcome(status="passed")).because("no book to play")
        work = work or self.work
        self.call(snapshot_worktree_state)
        self.call(story_base_of, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id, services=covered.services)
        target = self.call(stack_target, self.ctx.story_slug, self._lease(), services=list(covered.services))
        stack = self.call(ensure_stack, target)
        if stack.ready == "no":
            question = gate("the QA stack", f"The stack did not come up at step `{stack.failed_step}`.\n\n{stack.notes}")
            return Continue(stack, self.operator, question=question, state="start", value=work).because("the stack is not up: ask")
        return Continue(stack, self.play, work=work).because("the stack is up")

    def _red(
        self,
        work: Work,
        problems: list[str],
        stopped: list[str],
        closed_cases: list[str] | None = None,
        checked: bool | None = None,
    ) -> Continue | Done:
        """Hand everything red to the builder, or to the operator when a journey outlived its own limit again after a repair."""
        again = self.call(note_overrun, self.ctx.spec_dir, stopped, list(self.output(covered_services).services)).again if stopped else []
        if again:
            question = gate("the story's happy path", overran_again_text(again, "\n\n".join(problems)))
            return Continue(None, self.operator, question=question, state="play", value=work).because("over its time twice: ask")
        return self._end(work, "refix", problems, closed_cases, checked=checked)

    def _hold_tests(self, work: Work, record: CheckRecord, accepted: list[str]) -> Continue | tuple[list[str], list[str]]:
        """Run the checker's tests again. A changed test goes to the resolver, which accepts the change or restores the test. Each red one is a problem for the builder."""
        held = self.call(hold_tests, record, self.output(stack_target))
        self.call(record_repair, self.ctx.spec_dir, record, held)
        known = set(accepted)
        unaccepted = [path for path in held.changed if path not in known]
        if unaccepted:
            question = gate("the checker's tests", changed_tests_text(unaccepted, record))
            return Continue(held, self.operator, question=question, state="play", value=work, carry={"accepted": held.changed}).because("the checker's test was changed: ask")
        still_changed = [path for path in held.changed if path in known]
        if still_changed and work.note.strip():
            self.call(accept_tests, self.ctx.spec_dir, still_changed)
        closed = [defect_case(work, defect).id for defect in record.defects if not red_test(defect, held)]
        return [gate("the checker's tests", text) for text in held.red], closed

    def _unheld(self, read: BookReadings, labels: dict[str, str]) -> list[str]:
        """What each book fails to hold: a red check, or the gaps and the uncovered code of a book whose check is green."""
        found: list[str] = []
        for name, label in labels.items():
            if (book := read.checks[name]).exit_code:
                found.append(gate(f"ostler book check {label}", book.output))
                continue
            if read.decisions[name].gaps:
                found.append(gate(f"ostler book missing {label}", gaps_text(read.decisions[name])))
            plan = read.plans[name]
            if plan.exit_code == AFFECTED_USAGE_EXIT:
                found.append(gate(f"ostler book affected {label}", plan.output))
            elif plan.uncovered:
                found.append(gate(f"ostler book affected {label}", uncovered_text(name, plan)))
        return found

    def play(self, work: Work, accepted: list[str] | None = None) -> Continue | Done:
        """Run the checker's tests, check every covered service's book, and play the one journey that proves the story. Everything red goes to the builder in one answer, and so does a story with no such journey. A book that cannot be read ends the pass before the play. Green goes to the stamp."""
        services = self.output(covered_services).services
        target = self.output(stack_target)
        out_dir = str(Path(self.ctx.spec_dir) / BOOK_OUT)
        if parked := self._hold_or_ensure(work, "play"):
            return parked
        checked = self.call(read_check, self.ctx.spec_dir, self._criteria())
        held_result = self._hold_tests(work, checked, accepted or []) if checked.closed else ([], [])
        if isinstance(held_result, Continue):
            return held_result
        problems, closed_cases = held_result
        labels = {name: module_name(service_package(self.repo_dir, self.workspace, name), name) for name in services}
        read = self.call(read_books, list(services), self.ctx.spec_dir, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id)
        problems += self._unheld(read, labels)
        plans = list(read.plans.values())
        self.call(write_qa_plan, self.ctx.spec_dir, plans)
        if len(plans) < len(services) or any(plan.exit_code == AFFECTED_USAGE_EXIT for plan in plans):
            return self._end(work, "refix", problems, closed_cases, checked=checked.closed)
        stopped: list[str] = []
        surfaces = self.call(surface_plan, list(services), read.plans, self._preexisting(), self.ctx.story_slug, self.ctx.story_id)
        if surfaces.layered:
            spec_out = str(Path(self.ctx.spec_dir))
            if surfaces.plays:
                for idx, item in enumerate(surfaces.plays):
                    shown = ", ".join(item.entries) if item.entries else "whole book"
                    target_label = item.module or labels.get(item.service, item.service)
                    self.logger.info("playing %s of %s", shown, target_label, extra={"activity": True})
                    play = self.call(
                        book_run,
                        item.service,
                        item.entries,
                        target.copy_of(item.service).lease,
                        spec_out,
                        [],
                        idx == 0,
                        module=item.module,
                        append_qa=idx > 0,
                        whole=item.whole,
                    )
                    summary_path = HappyPath(service=item.service, journey=(item.entries[0] if item.entries else "whole"))
                    self.call(write_qa_plan, self.ctx.spec_dir, plans, summary_path, play.exit_code)
                    name = f"ostler book run {target_label}"
                    if play.exit_code == ENVIRONMENT_EXIT:
                        return Continue(play, self.operator, question=gate(name, play.output), state="play", value=work).because("the play could not run: ask")
                    if play.exit_code:
                        stopped += [f"{item.service}: {title}" for title in play.timeouts]
                        problems.append(gate(name, overran_text(stopped, play.output)))
                if not problems:
                    proof = self.call(verify_qa_proof, self.ctx.spec_dir)
                    if proof.exit_code:
                        problems.append(gate("qa proof", proof.output))
            elif total := sum(plan.changed for plan in plans if OUTSIDE_SYSTEM not in plan.reason):
                problems.append(gate("the story's happy path", unwritten_text(total)))
        else:
            path = self.call(happy_path, list(services), read.plans, self._preexisting(), self.ctx.story_slug, self.ctx.story_id)
            if path.journey:
                self.logger.info("playing the happy path %s of %s", path.journey, path.service, extra={"activity": True})
                play = self.call(book_run, path.service, [], target.copy_of(path.service).lease, out_dir, [path.journey], True)
                self.call(write_qa_plan, self.ctx.spec_dir, plans, path, play.exit_code)
                name = f"ostler book run {labels[path.service]}"
                if play.exit_code == ENVIRONMENT_EXIT:
                    return Continue(play, self.operator, question=gate(name, play.output), state="play", value=work).because("the play could not run: ask")
                if play.exit_code:
                    stopped = [f"{path.service}: {title}" for title in play.timeouts]
                    problems.append(gate(name, overran_text(stopped, play.output)))
            elif total := sum(plan.changed for plan in plans if OUTSIDE_SYSTEM not in plan.reason):
                problems.append(gate("the story's happy path", unwritten_text(total)))
        if problems:
            return self._red(work, problems, stopped, closed_cases, checked=checked.closed)
        return Continue(None, self.stamp, work=work.facing([]).told(""), closed_cases=closed_cases).because("the happy path is green")

    def stamp(self, work: Work, closed_cases: list[str] | None = None) -> Continue | Done:
        """Record the commit each book was judged at, commit the books, and pass."""
        stamped = self.call(
            stamp_books_verified, self.output(covered_services).services, story_slug=self.ctx.story_slug, story_id=self.ctx.story_id
        )
        if stamped.exit_code:
            return self._end(work, "refix", [gate("ostler book verified", stamped.output)], closed_cases)
        if refused := self._commit():
            return self._end(work, "refix", [gate("the book commit", refused)], closed_cases)
        return self._end(work, "passed", closed_cases=closed_cases)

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
