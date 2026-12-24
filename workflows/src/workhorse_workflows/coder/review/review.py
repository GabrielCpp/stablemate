"""Read the part of one story's change nobody read yet in a fresh session, check each candidate in another, and report the cases it misses."""
from __future__ import annotations

from typing import ClassVar, Literal

from workhorse.pyflow import (
    dry_run,
    AgentTimeout,
    AgentTurnFailed,
    Continue,
    Done,
    NodeNotRunError,
    Workflow,
    WorkflowFailed,
)
from workhorse.runner.failure import OutputParseError
from workhorse.worklist import WorkItem
from pydantic import PositiveInt

from workhorse_workflows.coder.review.nodes import (
    book_repository,
    checkout_state,
    record_review,
    resolve_review_target,
    write_review_report,
    written_decisions,
)
from workhorse_workflows.coder.resolve.resolution import product_dir
from workhorse_workflows.coder.review.report import top_line
from workhorse_workflows.coder.review.turns import options, reason
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.role.turn_limit import TURN_MINUTES
from workhorse_workflows.coder.review.value import (
    Candidate,
    CheckoutState,
    Reading,
    RepoRange,
    ReviewCategory,
    ReviewOutcome,
    Verification,
)
from workhorse_workflows.coder.work_item.value import WorkspaceDirs
from workhorse_workflows.coder.work_item.story import prepare_story, resolve_workspace_dirs
from workhorse_workflows.coder.work_item import Work, case, epic_of, labels_of, story_of
from workhorse_workflows.kit import head_sha
from workhorse_workflows.kit.agent_files import is_generated_target
from workhorse_workflows.kit.paths import book_args
from workhorse_workflows.kit.schema import schema_block


_IGNORED_CATEGORIES: frozenset[ReviewCategory] = frozenset({"Style"})


@dry_run(work={"item": {"id": "dry-run-story", "kind": "story", "payload": {"epic": "dry-run-epic"}}})
class Review(Workflow):
    """Read the commits of one proven work item, and report the missing cases a second reading confirms."""

    work: Work
    turn_minutes: PositiveInt = TURN_MINUTES

    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS

    ENGINE_WORKTREE: ClassVar[bool] = False

    def setup(self) -> WorkspaceDirs:
        """Every directory an agent turn in this run may read."""
        return self.call(resolve_workspace_dirs)

    def labels(self) -> dict[str, str]:
        """Which work item this run is on: what the run's activity line shows."""
        return labels_of(self.work.item)

    def start(self) -> Continue | Done:
        """List the story's commits, and record the checkouts as they stand."""
        story = self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))
        target = self.call(
            resolve_review_target,
            story.story_id,
            story.story_path,
            story.spec_dir,
            story.story_slug,
            read=self.work.read,
        )
        if not target.repos:
            status = "unread" if target.unreadable else "clean"
            return self._done(status, summary="; ".join(target.skipped))
        self.call(checkout_state, target.workspace_paths)
        return Continue(None, self.read, ranges=target.repos).because("target fixed: first reading")

    def read(self, ranges: list[RepoRange]) -> Continue | Done:
        """One fresh turn that lists the candidate defects of the story's commits."""
        self.logger.info("reading %d repo(s)", len(ranges), extra={"activity": True})
        try:
            reading = self.agent(
                "review/prompts/review-read.md",
                returns=Reading,
                **options(self, f"review:{self.run_id}:read", self.turn_minutes),
                args=self._args(ranges, self.work.read, result_schema=schema_block(Reading)),
            )
        except (AgentTimeout, AgentTurnFailed, OutputParseError) as ended:
            return self._done("unread", ranges, summary=f"the reading failed: {reason(ended)}")
        if reading.status == "unavailable":
            return self._done("unread", ranges, summary="the reader replied unavailable")
        actionable = [
            c
            for c in reading.candidates
            if c.category not in _IGNORED_CATEGORIES
            and not any(is_generated_target(c.target, r.path, r.generated) for r in ranges)
        ]
        ignored = len(reading.candidates) - len(actionable)
        if ignored:
            self.logger.info("ignored %d candidate(s) in filtered categories or generated files", ignored)
        if not actionable:
            return self._done("clean", ranges)
        return Continue(reading, self.verify, ranges=ranges, candidates=actionable).because(
            "candidates raised: verify them"
        )

    def verify(
        self, ranges: list[RepoRange], candidates: list[Candidate], attempt: int = 0
    ) -> Continue | Done:
        """One fresh turn that decides every candidate against the code. A confirmed one with a failing test of something that was asked for is a missing case, and any other is a remark."""
        self.logger.info("verifying %d candidate(s)", len(candidates), extra={"activity": True})
        try:
            verification = self.agent(
                "review/prompts/review-verify.md",
                returns=Verification,
                **options(self, f"review:{self.run_id}:verify:{attempt}", self.turn_minutes),
                args=self._args(
                    ranges,
                    result_schema=schema_block(Verification),
                    candidates=[c.model_dump() for c in candidates],
                ),
            )
        except (AgentTimeout, AgentTurnFailed, OutputParseError) as ended:
            if attempt == 0:
                return Continue(None, self.verify, ranges=ranges, candidates=candidates, attempt=1).because(
                    "verification failed once: try again"
                )
            return self._done("unread", ranges, summary=f"the verification failed twice: {reason(ended)}")
        covered: set[int] = set()
        cases: list[WorkItem] = []
        remarks: list[WorkItem] = []
        filtered = 0
        for verdict in verification.verdicts:
            if not 1 <= verdict.number <= len(candidates) or verdict.number in covered:
                continue
            covered.add(verdict.number)
            covered.update(m for m in verdict.merged if 1 <= m <= len(candidates))
            if verdict.outcome == "confirmed":
                if verdict.category in _IGNORED_CATEGORIES:
                    filtered += 1
                    continue
                found = case(self.work, verdict.target, verdict.issue, verdict.rule, verdict.source)
                found.payload.update(target=verdict.target, category=verdict.category, cause=verdict.evidence, test=verdict.test, failure=verdict.failure)
                (cases if verdict.owed else remarks).append(found)
        if filtered:
            self.logger.info("filtered %d confirmed finding(s) in ignored categories", filtered)
        if len(covered) < len(candidates):
            left = len(candidates) - len(covered)
            return self._done("unread", ranges, summary=f"the verification left {left} candidate(s) undecided")
        return self._done("findings" if cases else "clean", ranges, cases=cases, remarks=remarks)

    def _done(
        self,
        status: Literal["clean", "findings", "unread"],
        ranges: list[RepoRange] | None = None,
        *,
        cases: list[WorkItem] | None = None,
        remarks: list[WorkItem] | None = None,
        summary: str = "",
    ) -> Done:
        """Fail when a reading moved a checkout, record what was read unless it was unread, and report."""
        before = self._before()
        after = self.call(checkout_state, list(before.states)) if before.states else CheckoutState()
        moved = [p for p, state in before.states.items() if after.states.get(p) != state]
        if moved:
            details = []
            for p in moved:
                before_lines = set(before.porcelain.get(p, "").splitlines())
                added = [line for line in after.porcelain.get(p, "").splitlines() if line not in before_lines]
                details.append(f"{p}: {'; '.join(added)}" if added else f"{p}: head, branch, or file contents changed")
            raise WorkflowFailed(f"the review changed the checkout of {', '.join(moved)} ({'; '.join(details)})")
        report = ReviewOutcome(
            status=status,
            cases=cases or [],
            remarks=remarks or [],
            read={r.path: r.head for r in ranges or []} | self._book_read(before),
            summary=summary,
        )
        report = report.model_copy(update={"summary": top_line(report, len(ranges or []))})
        report = self.call(write_review_report, report, str(self.run_dir))
        if status != "unread" and ranges:
            story = self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))
            self.call(record_review, report, story.spec_dir, later=bool(self.work.read))
        self.logger.info("%s", report.summary, extra={"activity": True})
        return Done(report).because(f"review {report.status}")

    def _book_read(self, before: CheckoutState) -> dict[str, str]:
        """The commit the service books stood at, when a repository of their own holds them."""
        home = book_repository(self.repo_dir)
        head = head_sha(home) if home and home not in before.states else ""
        return {home: head} if head else {}

    def _before(self) -> CheckoutState:
        """The checkouts as `start` recorded them, or none when it recorded none."""
        try:
            return self.output(checkout_state)
        except NodeNotRunError:
            return CheckoutState()

    def _args(self, ranges: list[RepoRange], read: dict[str, str] | None = None, **extra: object) -> dict[str, object]:
        """What every review prompt reads about the change, with the turn's own values."""
        story = self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))
        return {
            "repos": [r.model_dump() for r in ranges],
            "has_story": True,
            "story_path": story.story_path,
            "spec_dir": story.spec_dir,
            "written_decisions": self.call(written_decisions, story.story_id, read=read or {}),
            "product_dir": str(product_dir(self.repo_dir)),
            **book_args(self.repo_dir),
            **extra,
        }


__all__ = ["Review"]
