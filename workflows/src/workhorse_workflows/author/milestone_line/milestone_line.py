"""Milestone Line: the main workflow of author, the only owner of a run."""
from __future__ import annotations

import json
import re
from typing import ClassVar

from pydantic import PositiveInt
from workhorse import gates
from workhorse import worklist as wl
from workhorse.pyflow import Await, Continue, Done, Workflow, WorkflowFailed, churn_detector
from workhorse_workflows.author.epic_split.epic_split import EpicSplit
from workhorse_workflows.author.epic_split.epics import done_epics, milestone_epics
from workhorse_workflows.author.epic_split.value import Epic, Epics
from workhorse_workflows.author.judge.judge import Judge
from workhorse_workflows.author.judge.value import Defect, GapSplit, Report, StoriesSplit, defects_text
from workhorse_workflows.author.milestone_line.artifacts import Dirty, dirty_paths
from workhorse_workflows.author.milestone_line.close import close_milestone
from workhorse_workflows.author.request.request import read_request, select_milestone
from workhorse_workflows.author.story_split.design import undelivered
from workhorse_workflows.author.story_split.story_split import StorySplit
from workhorse_workflows.author.story_split.value import Stories
from workhorse_workflows.coder.resolve.resolution import read_gate
from workhorse_workflows.coder.role.turn_limit import TURN_MINUTES
from workhorse_workflows.kit.answer import answer_below

EPIC = "epic"
ACTIVE = "active"
DONE = "done"
GATE = "operator.md"
ANSWER_LIMIT = 4000


def blocking(report: Report) -> list[Defect]:
    """The defects of a report that name what they break."""
    return [d for d in report.defects if d.breaks.strip()]


def by_epic(defects: list[Defect], epics: list[Epic]) -> dict[str, list[Defect]]:
    """The defects under the id of the epic each one targets."""
    held: dict[str, list[Defect]] = {}
    for defect in defects:
        epic = next((e.id for e in epics if re.search(rf"(?<![\w-]){re.escape(e.id)}(?![\w-])", defect.target)), "")
        if not epic:
            raise WorkflowFailed(f"no epic of the milestone holds `{defect.breaks}`: the judge named {defect.target!r}")
        held.setdefault(epic, []).append(defect)
    return held


def noted(defects: list[Defect]) -> str:
    """The defects as an epic's note on the work list."""
    return json.dumps([d.model_dump() for d in defects])


class Author(Workflow):
    """Author an approved milestone: split it, judge each split, and mark the milestone authored."""

    milestone: str = ""
    turn_minutes: PositiveInt = TURN_MINUTES
    amend: bool = False

    ENGINE_WORKTREE: ClassVar[bool] = False
    injects: ClassVar[tuple[str, ...]] = ("repo_dir",)
    max_transitions: ClassVar[int] = 2000
    start_state: ClassVar[str] = "epic_split"

    def setup(self) -> Dirty:
        """Find the milestone the run writes, and record what the artifacts folder already holds uncommitted."""
        self.call(select_milestone, self.milestone, amend=self.amend)
        return self.call(dirty_paths)

    def labels(self) -> dict[str, str]:
        """The epic in hand and how many are left."""
        left = [item for item in self.work_list.items(EPIC) if item.status != DONE]
        active = next((item.id for item in left if item.status in wl.DEFAULT_SCHEME.active), "")
        return {"epic": active, "left": str(len(left))}

    def _clean_after(self, subflow: str) -> None:
        """Fail the run naming `subflow` when it left the artifacts folder dirty beyond what the run found."""
        left = [p for p in self.call(dirty_paths).paths if p not in self.ctx.paths]
        if left:
            raise WorkflowFailed(f"{subflow} left uncommitted changes: {', '.join(left)}")

    @churn_detector(max=3)
    def epic_split(self, defects: list[Defect] | None = None) -> Continue:
        """Hand the milestone's request to Epic Split, or reuse existing epics when amending."""
        milestone = self.output(select_milestone)
        if self.amend and not defects:
            existing = self.call(milestone_epics, milestone.name, amend=True)
            if existing.epics:
                finished = set(self.call(done_epics, milestone.name, amend=True))
                filed = {item.id for item in self.work_list.items(EPIC)}
                self.work_list.add(
                    wl.WorkItem(id=e.id, kind=EPIC, order=i, payload=e.model_dump())
                    for i, e in enumerate(existing.epics)
                    if e.id not in filed
                )
                for epic in existing.epics:
                    if epic.id not in filed and epic.id in finished:
                        self.work_list.mark(epic.id, DONE, EPIC, note="")
                return Continue(existing, self.pick).because("amending: preserve existing epics")
        request = self.call(read_request, milestone.folder)
        epics: Epics = self.handoff(
            EpicSplit, milestone=milestone.name, request=request, defects=defects or [], amend=self.amend
        )
        self._clean_after("epic split")
        return Continue(epics, self.epic_judge, epics=epics).because("epics written: judge them")

    def epic_judge(self, epics: Epics) -> Continue:
        """Have the epics judged, and file them on the work list when the report is clean."""
        report: Report = self.handoff(
            Judge, milestone=self.output(select_milestone).name, split=epics, amend=self.amend
        )
        self._clean_after("judge")
        defects = blocking(report)
        if defects:
            return Continue(report, self.epic_split, defects=defects).because("defects stand: split again")
        filed = {item.id for item in self.work_list.items(EPIC)}
        self.work_list.add(
            wl.WorkItem(id=e.id, kind=EPIC, order=i, payload=e.model_dump())
            for i, e in enumerate(epics.epics)
            if e.id not in filed
        )
        return Continue(report, self.pick).because("epics clean: pick the first")

    def pick(self) -> Continue:
        """Claim the next epic in coding order, or look for what no story delivers when none is left."""
        taken = self.work_list.claim(1, kind=EPIC, strict=True)
        if not taken:
            return Continue(None, self.gap_judge).because("every epic is split: look for gaps")
        epic = Epic.model_validate(taken[0].payload)
        return Continue(epic, self.story_split, epic=epic, defects=self._last_defects("story_split", epic)).because("next epic: split it")

    @churn_detector(max=3, key=lambda epic, defects: epic.id)
    def story_split(self, epic: Epic, defects: list[Defect]) -> Continue:
        """Hand one epic to Story Split, with the defects on a rework."""
        stories: Stories = self.handoff(
            StorySplit, milestone=self.output(select_milestone).name, epic=epic, defects=defects, amend=self.amend
        )
        self._clean_after("story split")
        return Continue(stories, self.story_judge, epic=epic, stories=stories).because("stories written: judge them")

    def story_judge(self, epic: Epic, stories: Stories) -> Continue:
        """Have the epic's stories judged, and settle the epic when the report is clean."""
        report: Report = self.handoff(
            Judge,
            milestone=self.output(select_milestone).name,
            split=StoriesSplit(epic=epic, stories=stories.stories),
            amend=self.amend,
        )
        self._clean_after("judge")
        defects = blocking(report)
        if defects:
            self.work_list.mark(epic.id, ACTIVE, EPIC, note=noted(defects))
            return Continue(report, self.story_split, epic=epic, defects=defects).because("defects stand: split again")
        self.work_list.mark(epic.id, DONE, EPIC, note="")
        return Continue(report, self.pick).because("stories clean: epic done")

    def gap_judge(self) -> Continue:
        """Have the places no story delivers judged, and send back each epic that should hold one."""
        milestone = self.output(select_milestone).name
        gaps = self.call(undelivered, milestone, amend=self.amend).places
        if not gaps:
            return Continue(None, self.close).because("every place has its story")
        epics = [Epic.model_validate(item.payload) for item in self.work_list.items(EPIC)]
        report: Report = self.handoff(
            Judge, milestone=milestone, split=GapSplit(epics=epics, gaps=gaps), amend=self.amend
        )
        self._clean_after("judge")
        held = by_epic(blocking(report), epics)
        for epic, defects in held.items():
            self.work_list.requeue([epic], noted(defects), EPIC)
        if held:
            return Continue(report, self.pick).because("a place has no story: split its epic again")
        return Continue(report, self.close).because("no gap is a defect")

    def close(self) -> Done:
        """Check the written milestone and mark it authored."""
        authored = self.call(close_milestone, self.output(select_milestone).name, amend=self.amend)
        return Done(authored).because("milestone authored")

    def _last_defects(self, state: str, value: Epic | list[Defect] | None) -> list[Defect]:
        """The defects the split that asked was last sent back with."""
        if isinstance(value, Epic):
            note = next((i.note for i in self.work_list.items(EPIC) if i.id == value.id), "")
            return [Defect.model_validate(d) for d in json.loads(note)] if note else []
        return list(value or [])

    def operator(self, question: str, state: str, value: Epic | list[Defect] | None = None) -> Await | Continue:
        """Park on a gate with the question and the last defects, then enter the split again with the answer."""
        gate = self.run_dir / GATE
        text = gate.read_text(encoding="utf-8") if gate.is_file() else ""
        last = self._last_defects(state, value)
        body = f"{question}\n\nThe last defects:\n{defects_text(last)}"
        if gates.status_of(text) != "ANSWERED":
            return Await(gate, body, self.operator, question=question, state=state, value=value).because(
                "split spent its count: ask"
            )
        read_gate(self.logger, gate)
        answer = answer_below(text, body, ANSWER_LIMIT)
        told = [*last, Defect(kind="wrong", breaks="the operator's answer", target=state, repair=answer)]
        if isinstance(value, Epic):
            return Continue(None, self.story_split, epic=value, defects=told).because("answered: split again")
        return Continue(None, self.epic_split, defects=told).because("answered: split again")


__all__ = ["Author", "blocking", "by_epic", "noted"]
