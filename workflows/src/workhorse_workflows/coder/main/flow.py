"""`coder`: the run that works its launch's stories off one worklist, one dev owner per item."""
from __future__ import annotations

import inspect
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar, Literal

from pydantic import PositiveInt, model_validator
from workhorse import worklist as wl
from workhorse.pyflow import Await, Continue, Done, NodeNotRunError, Workflow, WorkflowFailed
from workhorse_workflows.coder.shared import causes, paths, roles, work
from workhorse_workflows.coder.docs import Docs
from workhorse_workflows.coder.fix import Fix
from workhorse_workflows.coder.fix_ci import FixCi
from workhorse_workflows.coder.dev import Dev
from workhorse_workflows.coder.book_qa import BookQa
from workhorse_workflows.coder.book_qa.nodes import changed_book_paths, covered_services, read_book_record
from workhorse_workflows.coder.qa import Qa
from workhorse_workflows.coder.qa.nodes import release_copy
from workhorse_workflows.kit.qa.runner import copy_lease
from workhorse_workflows.coder.shared.branches import held_question, merge_question, open_story
from workhorse_workflows.coder.shared.merges import check_dependencies, merge_story
from workhorse_workflows.coder.shared.owner import TURN_MINUTES
from workhorse_workflows.coder.shared.judge import JUDGE_PROFILE, Judge, Question, ReadingJudge, RuleJudge, Tiered, accepting, judge_args
from workhorse_workflows.coder.shared.schemas.judge import Ruling
from workhorse_workflows.coder.shared.worktree import snapshot_worktree_state
from workhorse_workflows.coder.main.nodes.pr import open_run_prs
from workhorse_workflows.coder.main.nodes.spec import record_spec_book_paths
from workhorse_workflows.coder.shared.queue import ALL_EPICS, begin_run, resolve_launch
from workhorse_workflows.coder.shared.story_commit import check_repos_clean, commit_book_delta, commit_leftovers, proof_scope, snapshot_proven_state, stamp_story_passed
from workhorse_workflows.coder.shared.story import prepare_story, resolve_workspace_dirs
from workhorse_workflows.coder.shared.schemas.docs import DocsResult
from workhorse_workflows.coder.shared.schemas.qa import QaFlowResult
from workhorse_workflows.coder.shared.schemas.queue import ReplanResult, StoryCheckout
from workhorse_workflows.coder.shared.schemas.story import StoryPaths, WorkspaceDirs


def _documented(result: DocsResult) -> bool:
    """Did the book end up true of this story?"""
    return result.status in ("passed", "not_applicable")


class Coder(Workflow):
    """Work every story the launch names, in order, each by one dev owner, and deliver the run."""

    mode: Literal["all", "epic", "story"] = "all"
    epic: str = ""
    story: str = ""
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    target_env: Literal["local", "dev"] = "local"
    base_branch: str = ""
    book_play_minutes: int = 15
    book_base_play: bool = True
    turn_minutes: PositiveInt = TURN_MINUTES

    injects: ClassVar[tuple[str, ...]] = paths.AMBIENT

    max_transitions: ClassVar[int] = 4000

    @model_validator(mode="after")
    def _infer_mode(self) -> Coder:
        if "mode" not in self.model_fields_set:
            inferred = "story" if self.story and (not self.epic or self.epic == ALL_EPICS) else ("epic" if self.epic and self.epic != ALL_EPICS and not self.story else self.mode)
            object.__setattr__(self, "mode", inferred)
        return self

    def setup(self) -> WorkspaceDirs:
        """Resolve every directory this run's agent turns may read, once."""
        return self.call(resolve_workspace_dirs)

    def labels(self) -> dict[str, str]:
        """Which item, which epic, which mode, how far through: what a run's activity line shows."""
        item = self._active
        return {
            "work_id": item.id if item else self.story,
            "epic": self._epic,
            "mode": self._mode,
            "progress": work.progress(self._worklist, item.id if item else None).progress,
        }


    def start(self) -> Continue:
        """File every story the launch names, in order."""
        self.call(begin_run, str(self.run_dir))
        launch = self.call(resolve_launch, self.epic, self.story, mode=self.mode)
        filed = work.file(
            self._worklist,
            work.story_items([entry.model_dump() for entry in launch.entries]),
            by="launch",
        )
        self.logger.info("filed %d of %d launch stories", len(filed), len(launch.entries))
        self.logger.info("each story works on its own branch")
        return Continue(launch, self.route)

    def route(self) -> Continue | Done:
        """Take the next story or follow-up off the worklist, or deliver the run when none is left."""
        causes.consolidate(self._worklist, self.logger)
        causes.own(self._judge(), self._worklist, self.logger)
        taken = self._worklist.claim(1, kind=work.PROGRESS_KINDS, strict=True)
        if taken:
            return Continue(None, self.prepare)
        self.logger.info("the worklist is done")
        return Continue(None, self.deliver)

    def _open_story(self, story: str) -> StoryCheckout:
        """Cut the story's branch and worktree from the operator's own checkout, whichever worktree the last story used."""
        kwargs = {"base_branch": self.base_branch} if self.base_branch else {}
        return self.call(open_story, story, repo_dir=self.repo_dir or "", **kwargs)

    def _fill(
        self,
        target: Callable[..., Any],
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
        *,
        skip: int = 0,
    ) -> dict[str, Any]:
        """The ambient fields, with `repo_dir` the story's worktree once one is open."""
        filled = super()._fill(target, args, kwargs, skip=skip)
        tree = self._story_tree()
        if not tree or "repo_dir" in kwargs:
            return filled
        try:
            params = inspect.signature(target).parameters
        except (TypeError, ValueError):
            return filled
        if "repo_dir" in params and "repo_dir" not in list(params)[skip : skip + len(args)]:
            filled["repo_dir"] = tree
        return filled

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

    def _epic_branch(self) -> str:
        """The epic branch of the last story opened, the one the run's PRs come from."""
        opened = self._opened()
        return opened.epic_branch if opened is not None else ""

    def _copy(self) -> str:
        """The stack copy every lane of this run plays on."""
        return copy_lease(self.run_id)

    def _release_run_copy(self) -> None:
        """Tear down this run's own stack copy at its end, and leave the shared one serving."""
        self.call(release_copy, near="", lease=self._copy())

    def prepare(self) -> Continue | Await:
        """Open the item's story worktree, resolve the story to paths, and record what was already dirty."""
        item = self._item
        self.call(check_dependencies, work.story_of(item), repo_dir=self.repo_dir or "")
        opened = self._open_story(work.story_of(item))
        if opened.held:
            return Await(
                self.run_dir / "branch-held.md",
                held_question([opened.held], opened.story_branch),
                self.prepare,
            )
        with self._opened_log().open("a", encoding="utf-8") as log:
            log.write(f"{opened.epic_branch}\t{item.payload.get('story_id') or item.id}\n")
        self.call(snapshot_worktree_state)
        story = self.call(prepare_story, work.story_of(item), self._epic)
        self.logger.info("preparing %s%s", item.id, self._progress(), extra={"activity": True})
        return Continue(story, self.specify)

    def specify(self) -> Continue:
        """Write the story's behaviour model and book delta before any code, or replan when the operator scoped its block to the epic."""
        result = self._specify()
        if not _documented(result):
            return Continue(result, self.replan, notes=result.notes)
        if result.status == "not_applicable":
            return Continue(result, self.dev)
        story = self._story
        covered = self.call(covered_services, list(story.story_services)).services
        book = self.call(changed_book_paths, covered, list(self._preexisting())).paths
        self.call(record_spec_book_paths, book)
        self.call(
            commit_book_delta,
            self._epic,
            story.story_slug,
            story.spec_dir,
            list(self._preexisting()),
            story_id=story.story_id,
            book_services=covered,
        )
        return Continue(result, self.dev)

    def dev(self, note: str = "") -> Continue:
        """Hand the item to its dev owner, which builds, reviews and fixes it, and answers every finding."""
        item = self._item
        self.logger.info("developing %s%s", item.id, self._progress(), extra={"activity": True})
        result = self.handoff(
            Dev,
            story=self._story.story_id,
            epic=self._story_epic(),
            operator_mode=self.operator_mode,
            turn_minutes=self.turn_minutes,
            target_env=self.target_env,
            lease=self._copy(),
            branch=self._branch(),
            epic_branch=self._epic_branch(),
            base_branch=self.base_branch,
            work_id=item.id,
            follow_up_title=str(item.payload.get("title") or ""),
            follow_up_reason=str(item.payload.get("reason") or ""),
            note=note,
            preexisting=self._preexisting(),
            worklist_dir=str(self.run_dir),
            spec_book_paths=self._spec_book_paths(),
        )
        if result.status == "replan":
            return Continue(result, self.replan, notes=result.operator_notes)
        return Continue(result, self.qa)

    def _book_qa(self) -> QaFlowResult:
        """The `BookQa` handoff: the story's plays and their end review."""
        return self.handoff(
            BookQa,
            story=self._story.story_id,
            epic=self._story_epic(),
            operator_mode=self.operator_mode,
            turn_minutes=self.turn_minutes,
            target_env=self.target_env,
            lease=self._copy(),
            book_play_minutes=self.book_play_minutes,
            book_base_play=self.book_base_play,
            preexisting=self._preexisting(),
        )

    def _booked(self) -> bool:
        """Did a service book judge this story? Its lane leaves a record naming the services it played."""
        return bool(self.call(read_book_record, self._story.spec_dir).services)

    def qa(self) -> Continue:
        """The first gate the item turns on: the service books and their end review, or what they found back to the dev owner. Only a story no book covers goes on to the scenario QA."""
        book = self._book_qa()
        sent_back = self._sent_back(book)
        if sent_back is not None:
            return sent_back
        if self._booked():
            self._snapshot_proven()
            return Continue(book, self.drain)
        return Continue(book, self.scenario_qa)

    def scenario_qa(self) -> Continue:
        """The scenario QA of the story: pass it, or send what it found back to the dev owner."""
        result = self.handoff(
            Qa,
            story=self._story.story_id,
            epic=self._story_epic(),
            operator_mode=self.operator_mode,
            turn_minutes=self.turn_minutes,
            target_env=self.target_env,
            lease=self._copy(),
            preexisting=self._preexisting(),
        )
        sent_back = self._sent_back(result)
        if sent_back is not None:
            return sent_back
        self._snapshot_proven()
        return Continue(result, self.drain)

    def _sent_back(self, result: QaFlowResult) -> Continue | None:
        """Where a QA verdict that is not a pass goes: the replan, or the dev owner with its findings."""
        if result.status == "replan":
            return Continue(result, self.replan, notes=result.operator_notes)
        if result.status == "refix":
            slug = self._story.story_slug
            self.logger.info("QA found product defects in %s — back to its dev owner", slug)
            number = work.next_round(self._worklist, self._item.id, "qa")
            findings = [f.model_dump() for f in result.findings]
            return Continue(result, self.refix, number=number, findings=findings)
        return None

    def refix(self, number: int = 1, findings: list[dict[str, Any]] | None = None) -> Continue:
        """File QA's findings against the item, and hand them to its dev owner to answer."""
        item = self._item
        filed = causes.file_findings(
            self._judge(), self._worklist, item.id, "qa", number, findings or [], by="qa"
        )
        self.logger.info("filed %d QA finding(s) against %s", len(filed), item.id)
        return Continue(None, self.dev)

    def replan(self, notes: str = "") -> Continue:
        """Rewrite the epic from what the operator said, and re-file its open stories."""
        epic = self._epic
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
                "operator_context": notes,
            },
        )
        if self._mode == "story":
            launch = self.call(resolve_launch, self.epic, self.story, mode="story")
        else:
            launch = self.call(resolve_launch, epic, mode="epic" if epic and epic != ALL_EPICS else "all")
        filed = work.amend(
            self._worklist, epic, [entry.model_dump() for entry in launch.entries]
        )
        self.logger.info("re-filed %d stories of %s after the replan", len(filed), epic)
        return Continue(result, self.route)

    def drain(self) -> Continue:
        """Hand the backlog to the `fix` flow, which drains it to dry and returns."""
        result = self.handoff(
            Fix,
            target_env=self.target_env,
            operator_mode=self.operator_mode,
            turn_minutes=self.turn_minutes,
        )
        return Continue(result, self.commit)

    def commit(self) -> Continue:
        """Stamp the item passed, committing or reproving what the later lanes left uncommitted first."""
        story = self._story
        if work.open_findings(self._worklist, self._item.id):
            causes.own(self._judge(), self._worklist, self.logger, owners={self._item.id})
        state = self.call(
            check_repos_clean, story.story_slug, story.spec_dir, list(self._preexisting())
        )
        if not state.clean:
            scope = self.call(
                proof_scope,
                story.story_slug,
                story.spec_dir,
                story.story_path,
                state.dirty,
                proven=list(self._proven()),
            )
            if scope.kind != "inert":
                return Continue(scope, self.reprove, dirty=state.dirty)
            self.call(
                commit_leftovers,
                self._epic,
                story.story_slug,
                story.spec_dir,
                state.dirty,
                story_id=story.story_id,
            )
        if self._item.kind == work.STORY:
            self.call(
                stamp_story_passed,
                self._epic,
                story.story_slug,
                story.story_path,
                story_id=story.story_id,
            )
        return Continue(state, self.merge)

    def merge(self) -> Continue | Await:
        """Merge the passed story into its epic branch, or park on the files that stopped it."""
        outcome = self.call(merge_story, work.story_of(self._item))
        if outcome.conflicts or outcome.held:
            return Await(self.run_dir / "merge-held.md", merge_question(outcome), self.merge)
        return Continue(outcome, self.standing)

    def reprove(self, dirty: list[str] | None = None) -> Continue:
        """Rerun the proof the leftovers reopen, then commit them, or send what failed back to the dev owner."""
        story = self._story
        if self._booked():
            result = self._book_qa()
        else:
            result = self.handoff(
                Qa,
                story=story.story_id,
                epic=self._story_epic(),
                operator_mode=self.operator_mode,
                turn_minutes=self.turn_minutes,
                target_env=self.target_env,
                lease=self._copy(),
                preexisting=self._preexisting(),
                rerun=True,
            )
        sent_back = self._sent_back(result)
        if sent_back is not None:
            return sent_back
        self._snapshot_proven()
        self.call(
            commit_leftovers,
            self._epic,
            story.story_slug,
            story.spec_dir,
            dirty or [],
            story_id=story.story_id,
        )
        return Continue(result, self.commit)

    def standing(self) -> Continue:
        """The item passed: mark it done on the run's worklist."""
        item = self._item
        work.move(self._worklist, [item.id], work.DONE, kind=item.kind, by="standing")
        self.logger.info("%s is done%s", item.id, self._progress(), extra={"activity": True})
        return Continue(None, self.route)

    def deliver(self) -> Continue | Done:
        """Open each touched epic's PR in every repo it changed."""
        opened = self._opened()
        if opened is None:
            self.logger.info("no story was opened — nothing to deliver")
            self._release_run_copy()
            return Done(None)
        story = self._launched_story()
        urls: list[str] = []
        last = None
        for branch, epic, stories in self._epics_touched():
            last = self.call(
                open_run_prs,
                branch,
                opened.base_branch,
                "" if self._mode == "story" else epic,
                story.story_path if story else "",
                story.story_slug if story else "",
                stories,
            )
            if not last.pr_urls:
                self.logger.info("no PR opened for %s — nothing to wait on", branch)
            urls.extend(last.pr_urls)
        if not urls:
            self._release_run_copy()
            return Done(last)
        return Continue(last, self.ship)

    def ship(self) -> Done:
        """Hand each epic's PRs to the ship lane, which gets CI green and leaves the merge to a reviewer."""
        shipped = None
        for branch, _, _ in self._epics_touched():
            shipped = self.handoff(
                FixCi,
                branch=branch,
                base="",
                operator_mode=self.operator_mode,
                turn_minutes=self.turn_minutes,
            )
            self.logger.info("shipped %s: %s", branch, shipped.summary)
        self._release_run_copy()
        return Done(shipped)

    def _epics_touched(self) -> list[tuple[str, str, list[str]]]:
        """Each epic the run delivered a story of, as its branch, its id and its delivered story ids, in the order the run reached them."""
        delivered = {
            str(it.payload.get("story_id") or it.id): str(it.payload.get("epic") or "")
            for it in self._worklist.items(work.STORY)
        }
        done = work.delivered(self._worklist)
        log = self._opened_log()
        lines = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
        grouped: dict[str, tuple[str, list[str]]] = {}
        for line in lines:
            branch, _, story_id = line.partition("\t")
            if story_id in done:
                held = grouped.setdefault(branch, (delivered.get(story_id, ""), []))[1]
                if story_id not in held:
                    held.append(story_id)
        return [(branch, epic, stories) for branch, (epic, stories) in grouped.items()]

    def _opened_log(self) -> Path:
        """The file that pairs each story the run opened with the epic branch it was cut off."""
        return self.run_dir / "epic-branches.tsv"

    def _specify(self) -> DocsResult:
        """The `Docs` handoff: the spec pass before dev."""
        return self.handoff(
            Docs,
            story=self._story.story_id,
            epic=self._story_epic(),
            target_env=self.target_env,
            preexisting=self._preexisting(),
            operator_mode=self.operator_mode,
            turn_minutes=self.turn_minutes,
        )

    def _snapshot_proven(self) -> None:
        """Record the leftovers the passing QA saw, so commit reproves only what moves after it."""
        story = self._story
        self.call(
            snapshot_proven_state, story.story_slug, story.spec_dir, list(self._preexisting())
        )

    def _proven(self) -> tuple[str, ...]:
        """The leftovers the last passing QA saw with their digests, or nothing when none passed."""
        try:
            return tuple(self.output(snapshot_proven_state).entries)
        except NodeNotRunError:
            return ()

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

    def _story_epic(self) -> str:
        """`prepare_story.story_epic or _epic` — the *story's* epic."""
        return self._story.story_epic or self._epic

    @property
    def _worklist(self) -> wl.WorkList:
        """The run's worklist, read from disk each time."""
        return work.worklist(self.run_dir)

    @property
    def _active(self) -> wl.WorkItem | None:
        """The story or follow-up `route` claimed, or nothing between items."""
        return next(
            (it for it in self._worklist.items(work.PROGRESS_KINDS) if it.status == work.ACTIVE),
            None,
        )

    @property
    def _item(self) -> wl.WorkItem:
        """The story or follow-up this iteration is working."""
        item = self._active
        if item is None:
            raise WorkflowFailed("no story or follow-up is active on the worklist")
        return item

    @property
    def _mode(self) -> str:
        """`epic` or `story`, as the launch resolved it."""
        try:
            return self.output(resolve_launch).mode
        except NodeNotRunError:
            return "story" if self.story else "epic"

    @property
    def _epic(self) -> str:
        """The epic of the item being worked, or the one the launch named."""
        item = self._active
        epic = str(item.payload.get("epic") or "") if item is not None else ""
        return epic or ("" if self.epic == ALL_EPICS else self.epic)

    def _branch(self) -> str:
        """The branch planned code repos are put on, or nothing when every repo keeps its own."""
        opened = self._opened()
        return opened.story_branch if opened is not None else ""

    def _launched_story(self) -> StoryPaths | None:
        """The story a story launch worked, as `prepare` resolved it, or nothing for an epic launch."""
        if self._mode != "story":
            return None
        try:
            return self.output(prepare_story)
        except NodeNotRunError:
            return None

    def _progress(self) -> str:
        """The ` · 3/7` suffix an activity line carries when the run knows how far through it is."""
        item = self._active
        progress = work.progress(self._worklist, item.id if item else None).progress
        return f" · {progress}" if progress else ""

    def _preexisting(self) -> tuple[str, ...]:
        """What `prepare`'s snapshot found already dirty, or nothing when it never ran."""
        try:
            return tuple(self.output(snapshot_worktree_state).entries)
        except NodeNotRunError:
            return ()

    def _dirs(self) -> list[str]:
        """The directories every agent turn in this graph may read."""
        return list(self.ctx.dirs)

    @property
    def _story(self) -> StoryPaths:
        """The story this iteration is building, as `prepare` resolved it."""
        return self.output(prepare_story)

