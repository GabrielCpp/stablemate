"""`coder`: the main workflow, the only owner of a run. It walks each work item through the subflows and delivers the run."""
from __future__ import annotations

from pathlib import Path
from typing import ClassVar, Literal

from pydantic import PositiveInt
from workhorse import worklist as wl
from workhorse.pyflow import Await, Continue, Done, NodeNotRunError, Workflow, WorkflowFailed
from workhorse_workflows.coder.shared import causes, paths, roles
from workhorse_workflows.coder.shared import work as listing
from workhorse_workflows.coder.docs import Docs
from workhorse_workflows.coder.fix_ci import FixCi
from workhorse_workflows.coder.settle import Settle
from workhorse_workflows.coder.dev import Dev
from workhorse_workflows.coder.review import Review
from workhorse_workflows.coder.shared.schemas.review import ReviewOutcome
from workhorse_workflows.coder.book_qa import BookQa
from workhorse_workflows.coder.book_qa.nodes import changed_book_paths, covered_services
from workhorse_workflows.coder.qa import Qa
from workhorse_workflows.coder.resolve import Resolve
from workhorse_workflows.coder.qa.nodes import release_copy
from workhorse_workflows.kit.qa.runner import copy_lease
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.work_item import Item, Outcome, Work
from workhorse_workflows.coder.story_line.defects import file_qa_findings, file_report, open_defects, settle_findings, tiered_judge
from workhorse_workflows.coder.shared.branches import held_question, hold_workspace, open_story, run_branch
from workhorse_workflows.coder.shared.launch import check_launch
from workhorse_workflows.coder.shared.merges import check_dependencies
from workhorse_workflows.coder.shared.squashing import record_tips, squash_story
from workhorse_workflows.coder.shared.owner import TURN_MINUTES
from workhorse_workflows.coder.shared.judge import JUDGE_PROFILE, Judge, Question, accepting, judge_args
from workhorse_workflows.coder.shared.schemas.judge import Ruling
from workhorse_workflows.coder.shared.worktree import snapshot_worktree_state
from workhorse_workflows.coder.story_line.ship import open_run_prs
from workhorse_workflows.coder.story_line.spec import record_spec_book_paths
from workhorse_workflows.coder.shared.queue import ALL_EPICS, begin_run, refuse_contradiction, resolve_launch
from workhorse_workflows.coder.shared.story_commit import check_repos_clean, commit_book_delta, commit_leftovers, stamp_story_passed
from workhorse_workflows.coder.shared.story import prepare_story, resolve_workspace_dirs
from workhorse_workflows.coder.shared.schemas.docs import DocsResult
from workhorse_workflows.coder.shared.schemas.qa import QaFlowResult
from workhorse_workflows.coder.shared.schemas.settle import SettleReport
from workhorse_workflows.coder.shared.schemas.queue import LaunchEntry, ReplanResult, StoryCheckout
from workhorse_workflows.coder.shared.schemas.story import StoryPaths, WorkspaceDirs


def _documented(result: DocsResult) -> bool:
    """Did the book end up true of this story?"""
    return result.status in ("passed", "not_applicable")


class Coder(Workflow):
    """The main workflow and only owner of a run: it files the launch's stories, walks each work item through the subflows in order and ships the run."""

    mode: Literal["all", "epic", "story"] = "all"
    epic: str = ""
    story: str = ""
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    target_env: Literal["local", "dev"] = "local"
    base_branch: str = ""
    book_play_minutes: int = 15
    turn_minutes: PositiveInt = TURN_MINUTES

    injects: ClassVar[tuple[str, ...]] = paths.RUN_SETTINGS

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
            "epic": self._epic_of(item),
            "mode": self._mode,
            "progress": listing.progress(self._worklist, item.id if item else None).progress,
        }

    def start(self) -> Continue | Await:
        """Settle the workspace, then file every story the launch names, in order."""
        refuse_contradiction(self.epic, self.story, self.mode)
        checked = self.call(
            check_launch,
            mode=self.mode,
            epic=self.epic,
            story=self.story,
            run_id=self.run_id,
            base_branch=self.base_branch,
            run_dir=str(self.run_dir),
            repo_dir=self.repo_dir or "",
        )
        settled = self.handoff(Settle, launch=True, own_runs=checked.continuing, turn_minutes=self.turn_minutes)
        held = self._held_line(settled, [checked.branch, checked.parent])
        if held:
            return Await(self.run_dir / "settle-held.md", held, self.start).because("settle holds the branch")
        self.call(begin_run, str(self.run_dir))
        launch = self.call(resolve_launch, self.epic, self.story, mode=self.mode)
        filed = listing.file(
            self._worklist,
            listing.story_items([entry.model_dump() for entry in launch.entries]),
            by="launch",
        )
        self.logger.info("filed %d of %d launch stories", len(filed), len(launch.entries))
        self._check_dependencies(launch.entries, checked.parent)
        self.logger.info("the run works on one branch")
        return Continue(launch, self.pick)

    @staticmethod
    def _held_line(report: SettleReport, branches: list[str]) -> str:
        """The settle line of the run's own branch or its parent when it waits or asks, else nothing."""
        for branch in branches:
            line = report.lines.get(branch, "")
            if line.startswith(("waiting", "asked")):
                return f"{branch} {line}"
        return ""

    def _check_dependencies(self, entries: list[LaunchEntry], base: str) -> None:
        """Refuse a story whose dependency is in neither trunk, the base branch nor earlier in the run, before any branch is cut."""
        shared = self.mode != "story"
        for index, entry in enumerate(entries):
            earlier = [ref for prior in entries[:index] for ref in (prior.slug, prior.id) if ref] if shared else []
            self.call(
                check_dependencies,
                entry.id or entry.slug,
                repo_dir=self.repo_dir or "",
                base_branch=base,
                earlier=earlier,
            )

    def pick(self) -> Continue:
        """Take the next follow-up, else the next story, off the worklist, or ship the run when none is left."""
        causes.consolidate(self._worklist, self.logger)
        taken = self._worklist.claim(1, kind=listing.FOLLOW_UP) or self._worklist.claim(
            1, kind=listing.STORY, strict=True
        )
        if taken:
            return Continue(None, self.open, work=Work(item=taken[0]))
        self.logger.info("the worklist is done")
        return Continue(None, self.ship)

    def _open_story(self, story: str) -> StoryCheckout:
        """Cut the story's branch and worktree from the operator's own checkout, whichever worktree the last story used."""
        kwargs = {"base_branch": self.base_branch} if self.base_branch else {}
        return self.call(
            open_story,
            story,
            repo_dir=self.repo_dir or "",
            branch=self._run_branch(story),
            run_dir=str(self.run_dir),
            **kwargs,
        )

    def _run_branch(self, story: str) -> str:
        """The one branch this run works on, whichever story is in hand."""
        return self.output(check_launch).branch or run_branch(self.repo_dir or "", self.mode, self.epic, story, self.run_id)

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

    def _copy(self) -> str:
        """The stack copy every lane of this run plays on."""
        return copy_lease(self.run_id)

    def _release_run_copy(self) -> None:
        """Tear down this run's own stack copy at its end, and leave the shared one serving."""
        self.call(release_copy, near="", lease=self._copy())

    def open(self, work: Work) -> Continue | Await:
        """Open the item's story worktree, resolve the story to paths, and record what was already dirty."""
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
            return Await(self.run_dir / "branch-held.md", asked, self.open, work=work)
        self.call(snapshot_worktree_state)
        story = self.call(prepare_story, listing.story_of(item), self._epic_of(item))
        self.call(record_tips, story.story_id, opened.story_branch, str(self.run_dir))
        self.logger.info("opening %s%s", item.id, self._progress(item), extra={"activity": True})
        if item.kind == listing.STORY:
            return Continue(story, self.specify, work=work)
        return Continue(story, self.dev, work=work)

    def specify(self, work: Work) -> Continue:
        """Write the story's behaviour model and book delta before any code, or replan when the operator scoped its block to the epic."""
        result = self._specify(work.item)
        if not _documented(result):
            return Continue(result, self.replan, work=work.told(result.notes))
        if result.status == "not_applicable":
            return Continue(result, self.dev, work=work)
        story = self._story
        covered = self.call(covered_services, list(story.story_services)).services
        book = self.call(changed_book_paths, covered, list(self._preexisting())).paths
        self.call(record_spec_book_paths, book, spec_dir=story.spec_dir)
        self.call(
            commit_book_delta,
            self._epic_of(work.item),
            story.story_slug,
            story.spec_dir,
            list(self._preexisting()),
            story_id=story.story_id,
            book_services=covered,
        )
        return Continue(result, self.dev, work=work)

    @churn_detector(max=5, key=lambda work: work.item.id)
    def dev(self, work: Work) -> Continue:
        """Hand the item to its dev owner, which builds it or repairs the defects open against it and answers each."""
        item = work.item
        self.logger.info("developing %s%s", item.id, self._progress(item), extra={"activity": True})
        handed = open_defects(self._worklist, item.id)
        result: Outcome = self.handoff(Dev, work=work.facing(handed))
        self._clean_after("dev")
        if result.status == "replan":
            return Continue(result, self.replan, work=work.told(result.notes))
        settle_findings(self._worklist, item.id)
        return Continue(result, self.review, work=work.told(""))

    def review(self, work: Work) -> Continue:
        """Hand the item's unread commits to a review, file the defects it confirms and prune the ones it closed."""
        item = work.item
        answered = open_defects(self._worklist, item.id)
        report: ReviewOutcome = self.handoff(Review, work=work.facing(answered))
        self._clean_after("review")
        if report.status == "unread":
            return Continue(
                report,
                self.operator,
                question=report.summary,
                state="review",
                value=work,
                mode=self.operator_mode,
            )
        file_report(self._worklist, report)
        if report.defects or report.still_open:
            return Continue(report, self.dev, work=work)
        return Continue(report, self.qa, work=work)

    def _clean_after(self, subflow: str) -> None:
        """Fail the run naming `subflow` when it left a repo dirty beyond what the run found."""
        story = self._story
        state = self.call(
            check_repos_clean, story.story_slug, story.spec_dir, list(self._preexisting()), skip_artifacts=True
        )
        if not state.clean:
            raise WorkflowFailed(f"{subflow} left uncommitted changes: {', '.join(state.dirty)}")

    def operator(self, question: str, state: str, value: Work, mode: Literal["auto", "human", "operator"] = "operator") -> Continue:
        """Ask through resolve, then enter the state the limit stopped again, with the answer as the work's note."""
        answer = self.handoff(Resolve, ask=value.told(question), operator_mode=mode)
        return Continue(None, getattr(self, state), work=value.told(answer))

    def _prove(self, work: Work) -> QaFlowResult:
        """The proof of the story: the books' play when a service of the story has a book, else the scenario QA."""
        story = self._story
        covered = self.call(
            covered_services, list(story.story_services), story_slug=story.story_slug, story_id=story.story_id
        ).services
        if covered:
            return self.handoff(
                BookQa,
                story=story.story_id,
                epic=self._story_epic(work.item),
                operator_mode=self.operator_mode,
                turn_minutes=self.turn_minutes,
                target_env=self.target_env,
                lease=self._copy(),
                book_play_minutes=self.book_play_minutes,
                preexisting=self._preexisting(),
            )
        return self.handoff(
            Qa,
            story=story.story_id,
            epic=self._story_epic(work.item),
            operator_mode=self.operator_mode,
            turn_minutes=self.turn_minutes,
            target_env=self.target_env,
            lease=self._copy(),
            preexisting=self._preexisting(),
        )

    def qa(self, work: Work) -> Continue:
        """Prove the item: pass it to close, or send what the proof found back to the dev owner."""
        result = self._prove(work)
        sent_back = self._sent_back(result, work)
        if sent_back is not None:
            return sent_back
        return Continue(result, self.close, work=work)

    def _sent_back(self, result: QaFlowResult, work: Work) -> Continue | None:
        """Where a QA verdict that is not a pass goes: the replan, or the dev owner with its findings filed."""
        if result.status == "replan":
            return Continue(result, self.replan, work=work.told(result.operator_notes))
        if result.status == "refix":
            item = work.item
            self.logger.info("QA found product defects in %s — back to its dev owner", item.id)
            file_qa_findings(self._judge(), self._worklist, item.id, result, self.logger)
            return Continue(result, self.dev, work=work.told(""))
        return None

    def replan(self, work: Work) -> Continue:
        """Rewrite the epic from what the operator said, and re-file its open stories."""
        epic = self._epic_of(work.item)
        self.logger.info("replanning epic %s", epic, extra={"activity": True})
        turn = roles.turn(self, "replan-epic", returns=ReplanResult)
        result = self.agent(
            turn.prompt,
            returns=turn.returns,
            power="high",
            add_dirs=self._dirs(),
            args=turn.args | {
                "epic": epic,
                "story_slug": self._story.story_slug,
                "story_id": self._story.story_id,
                "story_path": self._story.story_path,
                "spec_dir": self._story.spec_dir,
                "operator_context": work.note,
            },
        )
        if self._mode == "story":
            launch = self.call(resolve_launch, self.epic, self.story, mode="story")
        else:
            launch = self.call(resolve_launch, epic, mode="epic" if epic and epic != ALL_EPICS else "all")
        filed = listing.amend(
            self._worklist, epic, [entry.model_dump() for entry in launch.entries]
        )
        self.logger.info("re-filed %d stories of %s after the replan", len(filed), epic)
        return Continue(result, self.pick)

    def close(self, work: Work) -> Continue:
        """Close a proven item: own its findings, commit what the proof left uncommitted, stamp a story passed, fold its commits and mark it done."""
        item = work.item
        story = self._story
        causes.own(self._judge(), self._worklist, self.logger, owners={item.id})
        state = self.call(
            check_repos_clean, story.story_slug, story.spec_dir, list(self._preexisting())
        )
        if not state.clean:
            self.call(
                commit_leftovers,
                self._epic_of(item),
                story.story_slug,
                story.spec_dir,
                state.dirty,
                story_id=story.story_id,
            )
        if item.kind == listing.STORY:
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
        return Continue(None, self.pick)

    def ship(self) -> Done:
        """Open the run branch's PR in every repo it changed, and hand them to the ship lane, which gets CI green and leaves the merge to a reviewer."""
        opened = self._opened()
        if opened is None:
            self.logger.info("no story was opened — nothing to deliver")
            self._release_run_copy()
            return Done(None)
        story = self._launched_story()
        last = self.call(
            open_run_prs,
            opened.story_branch,
            opened.base_branch,
            self.epic if self.mode == "epic" else "",
            story.story_path if story else "",
            story.story_slug if story else "",
            listing.delivered(self._worklist),
            run_id=self.run_id,
        )
        if not last.pr_urls:
            self.logger.info("no PR opened for %s — nothing to wait on", opened.story_branch)
            self._release_run_copy()
            return Done(last)
        shipped = self.handoff(
            FixCi,
            branch=opened.story_branch,
            base="",
            operator_mode=self.operator_mode,
            turn_minutes=self.turn_minutes,
        )
        self.logger.info("shipped %s: %s", opened.story_branch, shipped.summary)
        self._release_run_copy()
        return Done(shipped)

    def _specify(self, item: Item) -> DocsResult:
        """The `Docs` handoff: the spec pass before dev."""
        return self.handoff(
            Docs,
            story=self._story.story_id,
            epic=self._story_epic(item),
            target_env=self.target_env,
            preexisting=self._preexisting(),
            operator_mode=self.operator_mode,
            turn_minutes=self.turn_minutes,
        )

    def _judge(self) -> Judge:
        """The one judge this flow asks: the word rule first, then one reading of what it left."""

        def read(question: Question) -> Ruling:
            return self.agent(
                "shared/prompts/judge.md",
                returns=Ruling,
                power="medium",
                profile=JUDGE_PROFILE,
                args=judge_args(question),
                accept=accepting(question),
            )

        return tiered_judge(read)

    def _story_epic(self, item: Item | None = None) -> str:
        """`prepare_story.story_epic or the item's epic` — the *story's* epic."""
        return self._story.story_epic or self._epic_of(item)

    @property
    def _worklist(self) -> wl.WorkList:
        """The run's worklist, read from disk each time."""
        return listing.worklist(self.run_dir)

    @property
    def _active(self) -> wl.WorkItem | None:
        """The story or follow-up `pick` claimed, read off the worklist for the places that hold no work."""
        return next(
            (it for it in self._worklist.items(listing.PROGRESS_KINDS) if it.status == listing.ACTIVE),
            None,
        )

    @property
    def _mode(self) -> str:
        """`epic` or `story`, as the launch resolved it."""
        try:
            return self.output(resolve_launch).mode
        except NodeNotRunError:
            return "story" if self.story else "epic"

    def _epic_of(self, item: Item | None) -> str:
        """The epic of the item, or the one the launch named."""
        epic = str(item.payload.get("epic") or "") if item is not None else ""
        return epic or ("" if self.epic == ALL_EPICS else self.epic)

    def _branch(self) -> str:
        """The branch planned code repos are put on, or nothing when every repo keeps its own."""
        opened = self._opened()
        return opened.story_branch if opened is not None else ""

    def _launched_story(self) -> StoryPaths | None:
        """The story a story launch worked, as `open` resolved it, or nothing for an epic launch."""
        if self._mode != "story":
            return None
        try:
            return self.output(prepare_story)
        except NodeNotRunError:
            return None

    def _progress(self, item: Item) -> str:
        """The ` · 3/7` suffix an activity line carries when the run knows how far through it is."""
        progress = listing.progress(self._worklist, item.id).progress
        return f" · {progress}" if progress else ""

    def _preexisting(self) -> tuple[str, ...]:
        """What `open`'s snapshot found already dirty, or nothing when it never ran."""
        try:
            return tuple(self.output(snapshot_worktree_state).entries)
        except NodeNotRunError:
            return ()

    def _dirs(self) -> list[str]:
        """The directories every agent turn in this graph may read."""
        return list(self.ctx.dirs)

    @property
    def _story(self) -> StoryPaths:
        """The story this iteration is building, as `open` resolved it."""
        return self.output(prepare_story)
