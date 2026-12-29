"""`coder`: the main workflow, the only owner of a run. It walks each work item through the subflows and delivers the run."""
from __future__ import annotations

from pathlib import Path
from typing import ClassVar, Literal

from pydantic import PositiveInt
from workhorse import worklist as wl
from workhorse.pyflow import Await, Continue, Done, NodeNotRunError, Workflow
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.work_item import work as listing
from workhorse_workflows.coder.settle.flow import Settle
from workhorse_workflows.coder.dev.dev import Dev
from workhorse_workflows.coder.dev.gates import failures
from workhorse_workflows.coder.dev.report import report_text
from workhorse_workflows.coder.qa.health import check_book_health
from workhorse_workflows.coder.qa.qa import Qa
from workhorse_workflows.coder.review.review import Review
from workhorse_workflows.coder.resolve.resolve import Resolve
from workhorse_workflows.coder.join.join import Join
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.work_item import Item, Outcome, Work
from workhorse_workflows.coder.story_line.cases import cases_of, close_cases, file_cases, moved_case
from workhorse_workflows.coder.story_line.proof import run_proof
from workhorse_workflows.coder.story_line.reconcile import (
    AMEND_GATE_FILE,
    amend_gate_text,
    reconcile_amendment,
    should_pause,
)
from workhorse_workflows.coder.story_line.remark import file_remarks
from workhorse_workflows.coder.run_branch.branch import (
    held_question,
    hold_workspace,
    open_story,
)
from workhorse_workflows.coder.launch.rule import check_launch
from workhorse_workflows.coder.launch.dependency import check_dependencies
from workhorse_workflows.coder.run_branch.fold import record_tips, squash_story
from workhorse_workflows.coder.role.turn_limit import TURN_MINUTES
from workhorse_workflows.coder.ship.ship import Ship
from workhorse_workflows.coder.launch.story import begin_run, refuse_contradiction, resolve_launch
from workhorse_workflows.coder.run_branch.story_commit import (
    stamp_story_passed,
    unstamp_story,
)
from workhorse_workflows.coder.work_item.story import prepare_story, resolve_workspace_dirs
from workhorse_workflows.coder.settle.value import SettleReport
from workhorse_workflows.coder.launch.value import LaunchEntry
from workhorse_workflows.coder.run_branch.value import StoryCheckout
from workhorse_workflows.coder.work_item.value import StoryPaths, WorkspaceDirs


class Coder(Workflow):
    """The main workflow and only owner of a run: it files the stories of one milestone, epic or story, walks each work item through the subflows in order and ships the run."""

    mode: Literal["milestone", "epic", "story"] = "milestone"
    milestone: str = ""
    epic: str = ""
    story: str = ""
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    target_env: Literal["local", "dev"] = "local"
    base_branch: str = ""
    turn_minutes: PositiveInt = TURN_MINUTES
    pause: str | bool = False

    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS

    ENGINE_WORKTREE: ClassVar[bool] = False

    max_transitions: ClassVar[int] = 4000

    def setup(self) -> WorkspaceDirs:
        """Resolve every directory this run's agent turns may read, once."""
        return self.call(resolve_workspace_dirs)

    def labels(self) -> dict[str, str]:
        """Which item, which epic, which mode, how far through: what a run's activity line shows."""
        item = self._active
        return {
            "work_id": item.id if item else self.story,
            "story": str(item.payload.get("story_id") or "") if item else "",
            "epic": self._epic_of(item),
            "mode": self.mode,
            "progress": listing.progress(self._worklist, item.id if item else None).progress,
        }

    def start(self) -> Continue | Await:
        """Settle the workspace, then file every story the launch names, in order."""
        refuse_contradiction(self.mode, self.milestone, self.epic, self.story)
        checked = self.call(
            check_launch,
            mode=self.mode,
            milestone=self.milestone,
            epic=self.epic,
            story=self.story,
            base_branch=self.base_branch,
            run_dir=str(self.run_dir),
            repo_dir=self.repo_dir or "",
        )
        settled = self.handoff(Settle, launch=True)
        held = self._held_line(settled, [checked.branch, checked.parent])
        if held:
            return Await(self.run_dir / "settle-held.md", held, self.start).because("settle holds the branch")
        self.call(begin_run, str(self.run_dir))
        launch = self.call(resolve_launch, checked.milestone, self.epic, self.story)
        filed = listing.file(
            self._worklist,
            listing.story_items([entry.model_dump() for entry in launch.entries]),
            by="launch",
        )
        self.logger.info("filed %d of %d launch stories", len(filed), len(launch.entries))
        self._check_dependencies(launch.entries, checked.parent)
        self.logger.info("the run works on one branch")
        return Continue(launch, self.health).because("the stories are filed")

    def health(self) -> Continue | Await:
        """Run each covered service book's Core Spine on the base checkout before Story 1."""
        checked = self.call(check_book_health, str(self.run_dir))
        if not checked.healthy:
            detail = "\n\n".join(checked.problems) or "Core Spine book health check failed."
            return Await(self.run_dir / "book-health.md", detail, self.health).because("book health is red: ask")
        return Continue(checked, self.pick).because("core spine green")

    @staticmethod
    def _held_line(report: SettleReport, branches: list[str]) -> str:
        """The settle line of the run's own branch or its parent when it waits or asks, else nothing."""
        for branch in branches:
            line = report.lines.get(branch, "")
            if line.startswith(("waiting", "asked")):
                return f"{branch} {line}"
        return ""

    def _check_dependencies(
        self, entries: list[LaunchEntry], base: str, prior_done: list[str] | None = None
    ) -> None:
        """Refuse a story whose dependency is in neither trunk, the base branch nor earlier in the run, before any branch is cut."""
        shared = self.mode != "story"
        base_earlier = list(prior_done or ()) if shared else []
        for index, entry in enumerate(entries):
            earlier = (
                [*base_earlier, *(ref for prior in entries[:index] for ref in (prior.slug, prior.id) if ref)]
                if shared
                else []
            )
            self.call(
                check_dependencies,
                entry.id or entry.slug,
                repo_dir=self.repo_dir or "",
                base_branch=base,
                earlier=earlier,
            )

    def pick(self) -> Continue | Await:
        """Take the next story off the worklist, park on the Amend Gate when paused, or join the run with its base when none is left."""
        if should_pause(self.run_dir, self.pause):
            checked = self.output(check_launch)
            return Await(
                self.run_dir / AMEND_GATE_FILE,
                amend_gate_text(checked.milestone, checked.branch),
                self.reconcile,
            ).because("paused at story boundary")
        taken = self._worklist.claim(1, kind=listing.STORY, strict=True)
        if taken:
            return Continue(None, self.open, work=Work(item=taken[0])).because("a story is left")
        self.logger.info("the worklist is done")
        return Continue(None, self.join).because("no story is left")

    def reconcile(self) -> Continue:
        """Sync an amended milestone onto the run's book branch, refresh the worklist keeping finished stories, and resume picking."""
        checked = self.output(check_launch)
        reconciled = self.call(
            reconcile_amendment,
            str(self.run_dir),
            checked.milestone,
            self.epic,
            self.story,
            checked.branch,
            self.pause,
        )
        self._check_dependencies(reconciled.entries, checked.parent, reconciled.done_refs)
        return Continue(reconciled, self.pick).because("resumed after amendment")

    def _open_story(self, story: str) -> StoryCheckout:
        """Cut the story's branch and worktree from the operator's own checkout, whichever worktree the last story used."""
        kwargs = {"base_branch": self.base_branch} if self.base_branch else {}
        return self.call(
            open_story,
            story,
            repo_dir=self.repo_dir or "",
            branch=self.output(check_launch).branch,
            run_dir=str(self.run_dir),
            **kwargs,
        )

    def active_repo_dir(self) -> str:
        """The story's worktree once one is open, else the launch directory."""
        return self._story_tree() or self.repo_dir

    def _story_tree(self) -> str:
        """The worktree the story in hand works in, or nothing before one is opened."""
        opened = self._opened()
        return opened.worktree if opened is not None and Path(opened.worktree).is_dir() else ""

    def _opened(self) -> StoryCheckout | None:
        """The last story opened, or nothing before one is."""
        try:
            return self.output(open_story)
        except NodeNotRunError:
            return None

    def open(self, work: Work) -> Continue | Await:
        """Open the item's story worktree and resolve the story to paths."""
        item = work.item
        opened = self._open_story(listing.story_of(item))
        asked = held_question([opened.held], opened.story_branch) if opened.held else opened.parked
        asked = asked or self.call(
            hold_workspace,
            branch=opened.story_branch,
            repo_dir=self.repo_dir or "",
            run_dir=str(self.run_dir),
            base_branch=self.base_branch or "",
        )
        if asked:
            return Await(self.run_dir / "branch-held.md", asked, self.open, work=work).because("the branch is held: ask")
        story = self.call(prepare_story, listing.story_of(item), self._epic_of(item))
        self.call(record_tips, story.story_id, opened.story_branch, str(self.run_dir))
        self.logger.info("opening %s%s", item.id, self._progress(item), extra={"activity": True})
        return Continue(story, self.build, work=work).because("the branch is ready")

    @churn_detector(max=4, key=lambda work: work.item.id)
    def build(self, work: Work) -> Continue:
        """Hand the story to its builder, with the checker's failing tests and whatever is red since the last build."""
        self.logger.info("building %s%s", work.item.id, self._progress(work.item), extra={"activity": True})
        result: Outcome = self.handoff(Dev, work=self._facing(work))
        return Continue(result, self.check, work=work.told("").facing([])).because("built and committed")

    def _facing(self, work: Work) -> Work:
        """This work with every case found against it, then what is red now."""
        return work.facing([*cases_of(self._worklist, work.item.id), *work.problems])

    def check(self, work: Work) -> Continue:
        """Play the story's books and the tests its reviewer left. What is red goes back to the builder."""
        outcome: Outcome = self.handoff(Qa, work=work)
        if outcome.closed_cases:
            close_cases(self._worklist, outcome.closed_cases)
        work = work.told("")
        if outcome.status == "passed" and outcome.checked and not outcome.closed_cases:
            return Continue(outcome, self.close, work=work).because("green, and reviewed before")
        if outcome.status == "passed":
            return Continue(outcome, self.review, work=work.facing([])).because("green, and never reviewed or repaired after review")
        self.logger.info("%s is red, back to its builder", work.item.id)
        return Continue(outcome, self.build, work=work.facing(outcome.problems)).because("a play or a reviewer's test is red")

    def review(self, work: Work) -> Continue:
        """Have a fresh session judge the story once. Each defect it proved goes back to the builder. None closes the story."""
        outcome: Outcome = self.handoff(Review, work=work, delivery=True)
        if outcome.remarks:
            self.call(file_remarks, outcome.remarks, self._story.story_id)
        if outcome.status == "passed":
            return Continue(outcome, self.close, work=work).because("no defect")
        file_cases(self._worklist, outcome.cases)
        self.logger.info("the review of %s proved %d defect(s)", work.item.id, len(outcome.cases))
        return Continue(outcome, self.build, work=work).because("a failing test shows a defect")

    def operator(self, question: str, state: str, value: Work, mode: Literal["auto", "human", "operator"] = "operator") -> Continue:
        """Ask through resolve, then enter the state that asked again, with the answer as the work's note. A spent limit names no mode, so it asks the operator."""
        answer = self.handoff(Resolve, ask=self._facing(value).told(question), operator_mode=mode)
        return Continue(None, getattr(self, state), work=value.told(answer)).because("answered: back to the state that asked")

    def close(self, work: Work) -> Continue:
        """Run every declared check over a proven item. What is red goes back to the builder. Then stamp the story passed, fold its commits and mark it done."""
        item = work.item
        story = self._story
        if red := [report_text(failure) for failure in failures(self, story)]:
            return Continue(None, self.build, work=work.facing(red)).because("a check is red")
        self.call(
            stamp_story_passed,
            self._epic_of(item),
            story.story_slug,
            story.story_path,
            story_id=story.story_id,
        )
        if self.mode != "story":
            self.call(
                squash_story,
                story.story_id,
                story.story_path,
                story.story_slug,
                self._branch(),
                str(self.run_dir),
            )
        listing.move(self._worklist, [item.id], listing.DONE, kind=item.kind, by="standing")
        self.logger.info("%s is done%s", item.id, self._progress(item), extra={"activity": True})
        return Continue(None, self.pick).because("the story is closed")

    def join(self) -> Continue:
        """Move the finished branch onto its base and prove it there. A journey the move broke is a case of the last story, which goes back to its builder."""
        opened = self._opened()
        if opened is None:
            return Continue(None, self.ship).because("no story was opened")
        checked = self.output(check_launch)
        joined = self.handoff(
            Join,
            branch=opened.story_branch,
            always_play=(self.mode != "story"),
            milestone=(checked.milestone if self.mode == "milestone" else ""),
        )
        if not joined.reds:
            return Continue(joined, self.ship).because("green on the new base")
        last = self._worklist.items(listing.STORY)[-1]
        work = Work(item=last)
        self.call(record_tips, self._story.story_id, opened.story_branch, str(self.run_dir), again=True)
        story = self._story
        self.call(
            unstamp_story,
            self._epic_of(last),
            story.story_slug,
            story.story_path,
            story_id=story.story_id,
        )
        file_cases(self._worklist, [moved_case(work, red) for red in joined.reds])
        listing.move(self._worklist, [last.id], listing.ACTIVE, kind=last.kind, by="standing")
        self.logger.info("%d journey(s) are red on the new base, back to the builder of %s", len(joined.reds), last.id)
        return Continue(joined, self.build, work=work).because("a journey is red on the new base")

    def ship(self) -> Done:
        """Hand the run branch to the ship subflow, which opens its pull requests and gets CI green."""
        opened = self._opened()
        if opened is None:
            self.logger.info("no story was opened — nothing to deliver")
            return Done(None).because("nothing to deliver")
        done = [listing.story_of(it) for it in self._worklist.items(listing.STORY) if it.status == listing.DONE]
        proof = self.call(run_proof, done)
        shipped = self.handoff(Ship, branch=opened.story_branch, base_branch=opened.base_branch, proof=proof)
        return Done(shipped).because("the pull requests are open and green")

    def _story_epic(self, item: Item | None = None) -> str:
        """`prepare_story.story_epic or the item's epic` — the *story's* epic."""
        return self._story.story_epic or self._epic_of(item)

    @property
    def _worklist(self) -> wl.WorkList:
        """The run's worklist, read from disk each time."""
        return listing.worklist(self.run_dir)

    @property
    def _active(self) -> wl.WorkItem | None:
        """The story `pick` claimed, read off the worklist for the places that hold no work."""
        return next(
            (it for it in self._worklist.items(listing.STORY) if it.status == listing.ACTIVE),
            None,
        )

    def _epic_of(self, item: Item | None) -> str:
        """The epic of the item, or the one the launch named."""
        epic = str(item.payload.get("epic") or "") if item is not None else ""
        return epic or self.epic

    def _branch(self) -> str:
        """The branch planned code repos are put on, or nothing when every repo keeps its own."""
        opened = self._opened()
        return opened.story_branch if opened is not None else ""

    def _progress(self, item: Item) -> str:
        """The ` · 3/7` suffix an activity line carries when the run knows how far through it is."""
        progress = listing.progress(self._worklist, item.id).progress
        return f" · {progress}" if progress else ""

    @property
    def _story(self) -> StoryPaths:
        """The story this iteration is building, as `open` resolved it."""
        return self.output(prepare_story)
