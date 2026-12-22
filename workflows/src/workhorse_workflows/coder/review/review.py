"""Read one item's unread commits in fresh sessions, check each candidate in another, and report what held."""
from __future__ import annotations

from pathlib import Path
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
from git.exc import GitError
from pydantic import PositiveInt

from workhorse_workflows.coder.review.nodes import (
    checkout_state,
    record_review,
    resolve_review_target,
    stored_review,
    write_review_report,
)
from workhorse_workflows.coder.review.report import top_line
from workhorse_workflows.coder.review.turns import options, reason
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.role.turn_limit import TURN_MINUTES
from workhorse_workflows.coder.run_branch.story_base import story_base
from workhorse_workflows.coder.dev.result_check import ANSWERS_FILE, answer_sections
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
from workhorse_workflows.coder.work_item import Work, defect, epic_of, labels_of, story_of
from workhorse_workflows.kit.git import is_ancestor
from workhorse_workflows.kit.schema import schema_block
from workhorse_workflows.kit.workspace import resolve_workspace


_IGNORED_CATEGORIES: frozenset[ReviewCategory] = frozenset({"Style"})


@dry_run(work={"item": {"id": "dry-run-story", "kind": "story", "payload": {"epic": "dry-run-epic"}}})
class Review(Workflow):
    """Read the commits of one work item that no reading has covered, and report the defects a second reading confirms."""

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

    def _starts(self, heads: dict[str, str], story_id: str, story_slug: str) -> dict[str, str]:
        """Where each repo's reading starts: the head a reading recorded while the branch still holds it, else where the story's own work begins there."""
        starts = dict(heads)
        refs = tuple(dict.fromkeys(ref for ref in (story_id, story_slug) if ref))
        for entry in resolve_workspace(self.workspace, self.repo_dir).values():
            path = entry["path"]
            if path in starts and is_ancestor(path, starts[path], "HEAD"):
                continue
            try:
                starts[path] = story_base(Path(path), refs)
            except (GitError, ValueError):
                continue
        return starts

    def start(self) -> Continue | Done:
        """List the commits no reading has covered, and record the checkouts as they stand."""
        story = self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))
        held = stored_review(story.spec_dir)
        target = self.call(
            resolve_review_target,
            "",
            story.story_id,
            story.story_path,
            story.spec_dir,
            story.story_slug,
            bases=self._starts(held.heads, story.story_id, story.story_slug) if held and held.heads else None,
        )
        if not target.repos:
            status = "unread" if target.unreadable else "clean"
            return self._done(status, summary="; ".join(target.skipped))
        self.call(checkout_state, target.workspace_paths)
        return Continue(None, self.read, ranges=target.repos).because("target fixed: first reading")

    def read(self, ranges: list[RepoRange]) -> Continue | Done:
        """One fresh turn that lists the candidate defects of the story's unread commits."""
        self.logger.info("reading %d repo(s)", len(ranges), extra={"activity": True})
        try:
            reading = self.agent(
                "review/prompts/review-read.md",
                returns=Reading,
                **options(self, f"review:{self.run_id}:read", self.turn_minutes),
                args=self._args(ranges, result_schema=schema_block(Reading)),
            )
        except (AgentTimeout, AgentTurnFailed, OutputParseError) as ended:
            return self._done("unread", ranges, summary=f"the reading failed: {reason(ended)}")
        if reading.status == "unavailable":
            return self._done("unread", ranges, summary="the reader replied unavailable")
        actionable = [c for c in reading.candidates if c.category not in _IGNORED_CATEGORIES]
        ignored = len(reading.candidates) - len(actionable)
        if ignored:
            self.logger.info("ignored %d candidate(s) in filtered categories", ignored)
        if not actionable and not self.work.problems:
            return self._done("clean", ranges)
        return Continue(reading, self.verify, ranges=ranges, candidates=actionable).because(
            "candidates raised: verify them"
        )

    def verify(
        self, ranges: list[RepoRange], candidates: list[Candidate], attempt: int = 0
    ) -> Continue | Done:
        """One fresh turn that decides every candidate against the code and marks each defect the repair answered."""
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
                    answered=self._answered(),
                ),
            )
        except (AgentTimeout, AgentTurnFailed, OutputParseError) as ended:
            if attempt == 0:
                return Continue(None, self.verify, ranges=ranges, candidates=candidates, attempt=1).because(
                    "verification failed once: try again"
                )
            return self._done("unread", ranges, summary=f"the verification failed twice: {reason(ended)}")
        covered: set[int] = set()
        defects: list[WorkItem] = []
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
                found = defect(self.work, verdict.target, verdict.issue, verdict.repair)
                found.payload.update(target=verdict.target, category=verdict.category)
                if verdict.weight == "blocking":
                    defects.append(found)
                    continue
                remarks.append(found)
        if filtered:
            self.logger.info("filtered %d confirmed finding(s) in ignored categories", filtered)
        if len(covered) < len(candidates):
            left = len(candidates) - len(covered)
            return self._done("unread", ranges, summary=f"the verification left {left} candidate(s) undecided")
        problems = {line.split(": ", 1)[0].strip() for line in self.work.problems}
        marks = {m.id: m.outcome for m in verification.marks if m.id in problems}
        closed = [fid for fid in sorted(problems) if marks.get(fid) == "closed"]
        still_open = [fid for fid in sorted(problems) if marks.get(fid) != "closed"]
        status = "findings" if defects or still_open else "clean"
        return self._done(status, ranges, defects=defects, remarks=remarks, closed=closed, still_open=still_open)

    def _done(
        self,
        status: Literal["clean", "findings", "unread"],
        ranges: list[RepoRange] | None = None,
        *,
        defects: list[WorkItem] | None = None,
        remarks: list[WorkItem] | None = None,
        closed: list[str] | None = None,
        still_open: list[str] | None = None,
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
            defects=defects or [],
            remarks=remarks or [],
            closed=closed or [],
            still_open=still_open or [],
            summary=summary,
        )
        report = report.model_copy(update={"summary": top_line(report, len(ranges or []))})
        story = self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))
        held = stored_review(story.spec_dir)
        read_to = held.heads if held else {}
        report.of_build = bool(ranges) and not any(read_to.get(r.path) == r.base for r in ranges or [])
        report = self.call(write_review_report, report, str(self.run_dir))
        if status != "unread" and ranges:
            self.call(record_review, report, {r.path: r.head for r in ranges}, story.spec_dir)
        self.logger.info("%s", report.summary, extra={"activity": True})
        return Done(report).because(f"review {report.status}")

    def _before(self) -> CheckoutState:
        """The checkouts as `start` recorded them, or none when it recorded none."""
        try:
            return self.output(checkout_state)
        except NodeNotRunError:
            return CheckoutState()

    def _args(self, ranges: list[RepoRange], **extra: object) -> dict[str, object]:
        """What every review prompt reads about the change, with the turn's own values."""
        story = self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))
        return {
            "repos": [r.model_dump() for r in ranges],
            "has_story": True,
            "story_path": story.story_path,
            "spec_dir": story.spec_dir,
            **extra,
        }

    def _answered(self) -> list[dict[str, str]]:
        """Each defect the work hands back as answered, with the developer's section of the answer file."""
        story = self.call(prepare_story, story_of(self.work.item), epic_of(self.work.item))
        try:
            sections = answer_sections((Path(story.spec_dir) / ANSWERS_FILE).read_text(encoding="utf-8"))
        except OSError:
            sections = {}
        answered = []
        for line in self.work.problems:
            fid, _, text = line.partition(": ")
            answered.append({"id": fid.strip(), "summary": text.strip(), "answer": sections.get(fid.strip(), "")})
        return answered


__all__ = ["Review"]
