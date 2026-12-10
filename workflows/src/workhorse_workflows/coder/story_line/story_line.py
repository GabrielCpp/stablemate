"""`coder`: the main workflow, the only owner of a run. It walks each work item through the subflows and delivers the run."""
from __future__ import annotations

from pathlib import Path
from typing import ClassVar, Literal

from pydantic import PositiveInt
from workhorse import worklist as wl
from workhorse.pyflow import Await, Continue, Done, NodeNotRunError, Workflow
from workhorse_workflows.coder.shared import causes, paths, roles
from workhorse_workflows.coder.shared import work as listing
from workhorse_workflows.coder.docs import Docs
from workhorse_workflows.coder.fix_ci import FixCi
from workhorse_workflows.coder.settle import Settle
from workhorse_workflows.coder.dev import Dev
from workhorse_workflows.coder.book_qa import BookQa
from workhorse_workflows.coder.book_qa.nodes import changed_book_paths, covered_services
from workhorse_workflows.coder.qa import Qa
from workhorse_workflows.coder.qa.nodes import release_copy
from workhorse_workflows.kit.qa.runner import copy_lease
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.shared.dev import read_gate
from workhorse_workflows.coder.work_item import Item, Work
from workhorse_workflows.coder.shared.branches import held_question, open_story, run_branch
from workhorse_workflows.coder.shared.launch import check_launch
from workhorse_workflows.coder.shared.merges import check_dependencies
from workhorse_workflows.coder.shared.squashing import record_tips, squash_story
from workhorse_workflows.coder.shared.owner import TURN_MINUTES
from workhorse_workflows.coder.shared.judge import JUDGE_PROFILE, Judge, Question, ReadingJudge, RuleJudge, Tiered, accepting, judge_args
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

    injects: ClassVar[tuple[str, ...]] = paths.AMBIENT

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
        if opened.held:
            return Await(
                self.run_dir / "branch-held.md",
                held_question([opened.held], opened.story_branch),
                self.open,
                work=work,
            )
        if opened.parked:
            return Await(self.run_dir / "branch-held.md", opened.parked, self.open, work=work)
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
        self.call(record_spec_book_paths, book)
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
        """Hand the item to its dev owner, which builds, reviews and fixes it, and answers every finding."""
        item = work.item
        self.logger.info("developing %s%s", item.id, self._progress(item), extra={"activity": True})
        result = self.handoff(
            Dev,
            story=self._story.story_id,
            epic=self._story_epic(item),
            operator_mode=self.operator_mode,
            turn_minutes=self.turn_minutes,
            target_env=self.target_env,
            lease=self._copy(),
            branch=self._branch(),
            base_branch=self.base_branch,
            work_id=item.id,
            follow_up_title=str(item.payload.get("title") or ""),
            follow_up_reason=str(item.payload.get("reason") or ""),
            note=work.note,
            preexisting=self._preexisting(),
            worklist_dir=str(self.run_dir),
            spec_book_paths=self._spec_book_paths(),
        )
        if result.status == "replan":
            return Continue(result, self.replan, work=work.told(result.operator_notes))
        return Continue(result, self.qa, work=work)

    def operator(self, question: str, state: str, value: Work) -> Await:
        """Park on the churn gate with the question the limit asked."""
        return Await(self.run_dir / "churn.md", question, self.answer, state=state, value=value)

    def answer(self, state: str, value: Work) -> Continue:
        """Enter the state the limit stopped again, with the operator's answer as the work's note."""
        said = read_gate(self.logger, self.run_dir / "churn.md")
        return Continue(None, getattr(self, state), work=value.told(said.content))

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
            number = listing.next_round(self._worklist, item.id, "qa")
            filed = causes.file_findings(
                self._judge(),
                self._worklist,
                item.id,
                "qa",
                number,
                [f.model_dump() for f in result.findings],
                by="qa",
            )
            self.logger.info("filed %d QA finding(s) against %s", len(filed), item.id)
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

    def _spec_book_paths(self) -> tuple[str, ...]:
        """The executable-book paths the spec pass wrote for this story, or nothing when it never ran."""
        try:
            return tuple(self.output(record_spec_book_paths).book_paths)
        except NodeNotRunError:
            return ()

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

        return Tiered(RuleJudge({"cause": causes.cause_rule}), ReadingJudge(read))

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
