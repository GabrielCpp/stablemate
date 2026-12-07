"""Read one change in fresh sessions, check each candidate in another, and report what held."""
from __future__ import annotations

import time
from typing import Any, Literal

from workhorse.pyflow import AgentTimeout, AgentTurnFailed, Continue, Done, WorkflowFailed
from workhorse.runner.failure import OutputParseError

from workhorse_workflows.coder.review.base import Reviewing
from workhorse_workflows.coder.review.nodes import (
    checkout_state,
    resolve_review_target,
    write_review_report,
)
from workhorse_workflows.coder.review.report import top_line
from workhorse_workflows.coder.review.reviewers import Reviewer, named, ranked
from workhorse_workflows.coder.review.reviewers import offered as reviewers_offered
from workhorse_workflows.coder.review.turns import args, options
from workhorse_workflows.coder.review.turns import reason as _reason
from workhorse_workflows.coder.shared.schemas.review import (
    Candidate,
    ClosingFinding,
    Decided,
    Progress,
    Reading,
    ReviewFinding,
    ReviewReport,
    ReviewTarget,
    Verdict,
    Verification,
)
from workhorse_workflows.coder.shared.schemas.story import StoryPaths, WorkspaceDirs
from workhorse_workflows.coder.shared.story import prepare_story
from workhorse_workflows.kit.schema import schema_block

OBLIGATIONS = "stablemate-obligations"
SEQUENCES = "stablemate-sequences"
FOCUSES = {"sequences": SEQUENCES, "obligations": OBLIGATIONS}
SEQUENCE_DEPTHS = ("high", "xhigh", "max")


class Review(Reviewing):
    """Read a branch's change in fresh sessions, verify each candidate defect, and write a report. It files nothing."""

    base: str = ""
    story: str = ""
    epic: str = ""
    depth: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    bases: dict[str, str] | None = None
    repairs: tuple[ClosingFinding, ...] = ()
    reviewer: str = ""
    strict: bool = True
    repos: tuple[str, ...] = ()

    def setup(self) -> WorkspaceDirs:
        """Every directory an agent turn in this run may read: the repos it is pointed at, else the workspace's."""
        return WorkspaceDirs(dirs=list(self.repos)) if self.repos else super().setup()

    def start(self) -> Continue | Done:
        """Resolve the story when one is named and the repos to review, then record the checkouts as they stand."""
        if self.reviewer and named(self.cli, self.reviewer) is None:
            offered = ", ".join(r.name for r in reviewers_offered(self.cli))
            raise WorkflowFailed(f"{self._cli} offers no reviewer {self.reviewer!r}: choose one of {offered}")
        story = self.call(prepare_story, self.story, self.epic) if self.story else StoryPaths()
        story_args = (story.story_id, story.story_path, story.spec_dir, story.story_slug)
        target = self.call(resolve_review_target, self.base, *story_args, bases=self.bases, only=self.repos)
        if not target.repos:
            status = "unread" if target.unreadable else "nothing"
            composed = self._compose(status, Progress(shortfalls=tuple(target.skipped)))
            report = self.call(write_review_report, composed, str(self.run_dir))
            self.logger.info("%s", report.summary, extra={"activity": True})
            if report.status == "unread" and self.strict:
                raise WorkflowFailed(report.summary)
            return Done(report).because("no repo holds a change to read")
        before = self.call(checkout_state, target.workspace_paths)
        return Continue(before, self.read, before=before.states).because("target fixed: first reading")

    def read(
        self,
        reviewer: str = "",
        attempt: int = 0,
        shortfalls: tuple[str, ...] = (),
        seconds: float = 0.0,
        before: dict[str, str] | None = None,
    ) -> Continue:
        """One fresh turn by the reviewer named `reviewer`: its candidates, or a fall to the next rank."""
        roster = self._roster()
        rank = next((i for i, r in enumerate(roster) if r.name == reviewer), 0)
        if reviewer and roster[rank].name != reviewer:
            shortfalls = (*shortfalls, f"{reviewer} is not offered on {self._cli}")
        chosen = roster[rank]
        key = f"review:{self.run_id}:read:{rank}:{attempt}"
        self.logger.info(
            "reading with %s (rank %d, attempt %d)", chosen.name, rank + 1, attempt + 1,
            extra={"activity": True},
        )
        started = time.monotonic()
        try:
            reading = self.agent(
                "review/prompts/review-read.md",
                returns=Reading,
                **self._options(key),
                args=args(self, 
                    result_schema=schema_block(Reading),
                    reviewer_kind=chosen.kind,
                    skill=chosen.skill,
                    agent=chosen.agent,
                    command=chosen.command,
                    arguments=self._arguments(chosen),
                    sequences_turn=self._walks_sequences,
                ),
            )
        except (AgentTimeout, AgentTurnFailed, OutputParseError) as ended:
            seconds += time.monotonic() - started
            return self._read_failed(rank, attempt, shortfalls, seconds, before, _reason(ended))
        seconds += time.monotonic() - started
        if reading.status == "unavailable":
            if not chosen.shipped:
                reason = "it replied unavailable, which only a reviewer the CLI ships may"
                return self._read_failed(rank, attempt, shortfalls, seconds, before, reason)
            notice = f"{chosen.name} is not loaded on {self._cli}: {chosen.remedy}."
            return self._fall(rank, notice, shortfalls, seconds, before)
        candidates = tuple(c.model_copy(update={"source": chosen.name}) for c in reading.candidates)
        progress = Progress(reviewer=chosen.name, shortfalls=shortfalls, seconds=seconds, before=before)
        focuses = (
            *(("sequences",) if self._walks_sequences else ()),
            *(("obligations",) if chosen.shipped and self._target.story_id else ()),
        )
        return self._focused(progress, candidates, focuses)

    def focus(
        self,
        progress: Progress,
        candidates: tuple[Candidate, ...],
        focuses: tuple[str, ...],
        attempt: int = 0,
    ) -> Continue:
        """One fresh turn that reads the change for the first of `focuses` only."""
        focus, rest = focuses[0], focuses[1:]
        key = f"review:{self.run_id}:{focus}:{attempt}"
        self.logger.info("reading for %s (attempt %d)", focus, attempt + 1, extra={"activity": True})
        started = time.monotonic()
        reason = ""
        try:
            if focus == "sequences":
                reading = self.agent(
                    "review/prompts/review-sequences.md",
                    returns=Reading,
                    **self._options(key),
                    args=args(self, result_schema=schema_block(Reading)),
                )
            else:
                reading = self.agent(
                    "review/prompts/review-obligations.md",
                    returns=Reading,
                    **self._options(key),
                    args=args(self, result_schema=schema_block(Reading)),
                )
        except (AgentTimeout, AgentTurnFailed, OutputParseError) as ended:
            reading = None
            reason = _reason(ended)
        progress = progress.spent(time.monotonic() - started)
        if reading is not None and reading.status == "unavailable":
            reading = None
            reason = "it replied unavailable, which only a reviewer the CLI ships may"
        if reading is not None:
            raised = tuple(c.model_copy(update={"source": FOCUSES[focus]}) for c in reading.candidates)
            return self._focused(progress, candidates + raised, rest)
        if attempt == 0:
            return Continue(
                None, self.focus, progress=progress, candidates=candidates, focuses=focuses, attempt=1
            ).because(f"{focus} failed once: try again")
        notice = (
            f"the {focus} reading failed twice on {self._cli}: {reason}. "
            f"Its candidates are missing from the check."
        )
        return self._focused(progress.noted(notice), candidates, rest)

    def _focused(
        self, progress: Progress, candidates: tuple[Candidate, ...], focuses: tuple[str, ...]
    ) -> Continue:
        """The next focused reading, or the check once none is left."""
        if focuses:
            return Continue(
                None, self.focus, progress=progress, candidates=candidates, focuses=focuses
            ).because(f"{focuses[0]} reading next")
        return self._checked(progress, candidates)

    def verify(self, progress: Progress, candidates: tuple[Candidate, ...], attempt: int = 0) -> Continue:
        """One fresh turn that decides every candidate against the code, or leaves them all unverified."""
        key = f"review:{self.run_id}:verify:{attempt}"
        self.logger.info(
            "verifying %d candidate(s) (attempt %d)", len(candidates), attempt + 1, extra={"activity": True}
        )
        started = time.monotonic()
        try:
            verification = self.agent(
                "review/prompts/review-verify.md",
                returns=Verification,
                **self._options(key),
                args=args(self, 
                    result_schema=schema_block(Verification),
                    candidates=[c.model_dump() for c in candidates],
                ),
            )
        except (AgentTimeout, AgentTurnFailed, OutputParseError) as ended:
            progress = progress.spent(time.monotonic() - started)
            if attempt == 0:
                return Continue(
                    None, self.verify, progress=progress, candidates=candidates, attempt=1
                ).because("verification failed once: try again")
            notice = (
                f"the verification failed twice on {self._cli}: {_reason(ended)}. "
                f"All {len(candidates)} candidates are unverified."
            )
            return Continue(
                None, self.report, progress=progress.noted(notice), decided=Decided(unverified=candidates)
            ).because("verification failed twice: unverified")
        progress = progress.spent(time.monotonic() - started)
        decided = self._decided(candidates, verification)
        return Continue(verification, self.report, progress=progress, decided=decided).because(
            "verdicts in: report"
        )

    def report(
        self,
        progress: Progress = Progress(),
        decided: Decided = Decided(),
        unread: bool = False,
    ) -> Done:
        """Compare the checkouts, write the report, and fail the run when nothing was read."""
        target = self._target
        after = self.call(checkout_state, target.workspace_paths).states
        moved = [p for p, state in (progress.before or {}).items() if after.get(p) != state]
        notices = (
            *target.skipped,
            *progress.shortfalls,
            *(f"the checkout of {p} changed during the review" for p in moved),
        )
        unread = unread or target.unreadable or bool(moved)
        status = (
            "unread" if unread
            else "findings" if decided.confirmed
            else "unverified" if decided.unverified
            else "clean"
        )
        composed = self._compose(status, progress.model_copy(update={"shortfalls": notices}), decided)
        report = self.call(write_review_report, composed, str(self.run_dir))
        for notice in report.shortfalls:
            self.logger.warning("%s", notice)
        self.logger.info("%s", report.summary, extra={"activity": True})
        if report.status == "unread" and self.strict:
            raise WorkflowFailed(report.summary)
        return Done(report).because(f"review {report.status}")

    def _checked(self, progress: Progress, candidates: tuple[Candidate, ...]) -> Continue:
        """Hand the candidates on to verification, or straight to the report when there are none."""
        if candidates:
            return Continue(None, self.verify, progress=progress, candidates=candidates).because(
                "candidates raised: verify them"
            )
        return Continue(None, self.report, progress=progress).because("no candidates: report clean")

    def _read_failed(
        self,
        rank: int,
        attempt: int,
        shortfalls: tuple[str, ...],
        seconds: float,
        before: dict[str, str] | None,
        reason: str,
    ) -> Continue:
        """Try the same reviewer once more, then fall a rank."""
        if attempt == 0:
            return Continue(
                None, self.read, reviewer=self._roster()[rank].name, attempt=1, shortfalls=shortfalls,
                seconds=seconds, before=before,
            ).because("read failed once: try again")
        notice = f"{self._roster()[rank].name} failed twice on {self._cli}: {reason}."
        return self._fall(rank, notice, shortfalls, seconds, before)

    def _fall(
        self,
        rank: int,
        notice: str,
        shortfalls: tuple[str, ...],
        seconds: float,
        before: dict[str, str] | None,
    ) -> Continue:
        """Record why the reviewer at `rank` was not used, and move to the next rank or to an unread report."""
        roster = self._roster()
        if rank + 1 < len(roster):
            used = f"{notice} Used {roster[rank + 1].name}."
            return Continue(
                None, self.read, reviewer=roster[rank + 1].name, attempt=0, shortfalls=(*shortfalls, used),
                seconds=seconds, before=before,
            ).because("fell a rank")
        progress = Progress(shortfalls=(*shortfalls, notice), seconds=seconds, before=before)
        return Continue(None, self.report, progress=progress, unread=True).because("no rank left: unread")

    def _decided(
        self, candidates: tuple[Candidate, ...], verification: Verification
    ) -> Decided:
        """Split the candidates into confirmed verdicts, dropped verdicts and candidates no verdict covers."""
        numbered = dict(enumerate(candidates, 1))
        covered: set[int] = set()
        confirmed: list[Verdict] = []
        dropped: list[Verdict] = []
        seen: set[int] = set()
        for verdict in verification.verdicts:
            if verdict.number not in numbered or verdict.number in seen:
                continue
            seen.add(verdict.number)
            covered.add(verdict.number)
            covered.update(m for m in verdict.merged if m in numbered and m != verdict.number)
            if verdict.outcome == "confirmed":
                confirmed.append(verdict)
                continue
            claimed = numbered[verdict.number]
            dropped.append(
                verdict.model_copy(
                    update={"target": verdict.target or claimed.target, "issue": verdict.issue or claimed.issue}
                )
            )
        unverified = tuple(c for n, c in numbered.items() if n not in covered)
        return Decided(confirmed=tuple(confirmed), dropped=tuple(dropped), unverified=unverified)

    def _compose(
        self,
        status: str,
        progress: Progress = Progress(),
        decided: Decided = Decided(),
    ) -> ReviewReport:
        """The report value, with its top line."""
        report = ReviewReport.model_validate(
            {
                "status": status,
                "findings": [
                    ReviewFinding(target=v.target, issue=v.issue, repair=v.repair, category=v.category or "Bug")
                    for v in decided.confirmed
                ],
                "confirmed": decided.confirmed,
                "dropped": decided.dropped,
                "unverified": decided.unverified,
                "cli": self.cli,
                "reviewer": progress.reviewer,
                "power": self.power,
                "shortfalls": progress.shortfalls,
                "reviewed": self._target.repos if status != "nothing" else [],
                "seconds": progress.seconds,
            },
            from_attributes=True,
        )
        return report.model_copy(update={"summary": top_line(report, self.base or "its trunk")})

    def _roster(self) -> tuple[Reviewer, ...]:
        """The reviewers this run may use, best first: the one it names, or every one the CLI offers."""
        forced = named(self.cli, self.reviewer) if self.reviewer else None
        return (forced,) if forced else ranked(self.cli)

    def _arguments(self, reviewer: Reviewer) -> str:
        """A skill reviewer's arguments, with the depth filled in."""
        return reviewer.arguments.format(depth=self.depth)

    @property
    def _walks_sequences(self) -> bool:
        """Whether a turn of its own walks the change through repeated calls and moving inputs."""
        return self.depth in SEQUENCE_DEPTHS

    def _options(self, key: str) -> dict[str, Any]:
        """The options of one fresh, capped turn on session chain `key`."""
        return options(self, key, self.power)

    @property
    def _cli(self) -> str:
        """The run's CLI as a notice names it."""
        return self.cli or "this CLI"

    @property
    def _target(self) -> ReviewTarget:
        """The target `start` resolved."""
        return self.output(resolve_review_target)


__all__ = ["Review"]
