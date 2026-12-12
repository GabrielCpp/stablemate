"""`settle`: keep every delivered branch current with what it was built on, and clear away the finished ones."""
from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import PositiveInt
from workhorse.pyflow import AgentTimeout, Continue, Done, Workflow
from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.resolve import Resolve
from workhorse_workflows.coder.settle.nodes import release_lock, sweep_deliveries, take_lock, write_report
from workhorse_workflows.coder.settle.sweep import key_of
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.role.turn_limit import (
    SILENCE_S,
    TURN_MINUTES,
    owner_profile,
    turn_seconds,
)
from workhorse_workflows.coder.shared.schemas.pr import MergeFixResult
from workhorse_workflows.coder.shared.schemas.queue import LaunchChecked
from workhorse_workflows.coder.shared.schemas.settle import SettleLoop
from workhorse_workflows.coder.work_item.value import WorkspaceDirs
from workhorse_workflows.coder.work_item.story import resolve_workspace_dirs
from workhorse_workflows.kit.schema import schema_block

KEPT = ("caught up", "landed", "retired")


def merged_lines(old: dict[str, str], new: dict[str, str]) -> dict[str, str]:
    """*old* with each line of *new* over it, except that a plain `open` never replaces a catch-up or a landing of the same pass."""
    out = dict(old)
    for branch, line in new.items():
        if line.startswith("open") and out.get(branch, "").startswith(KEPT):
            continue
        out[branch] = line
    return out


def _first_conflict(loop: SettleLoop) -> str:
    return key_of(loop.conflicts[0].branch, loop.conflicts[0].repo)


class Settle(Workflow):
    """Take the workspace's settle lock, sweep every delivery, resolve what conflicts, then report."""

    launch: bool = False
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    turn_minutes: PositiveInt = TURN_MINUTES

    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS

    ENGINE_WORKTREE: ClassVar[bool] = False

    max_transitions: ClassVar[int] = 4000

    @property
    def _turn_s(self) -> float:
        return turn_seconds(self.turn_minutes)

    @property
    def _own(self) -> list[str]:
        continuing: list[str] = []
        if self.launch:
            recorded = story_folder.launch_run_folder(self.run_dir) / "check_launch" / "output.json"
            try:
                continuing = LaunchChecked.model_validate_json(recorded.read_text(encoding="utf-8")).continuing
            except (OSError, ValueError):
                continuing = []
        return [str(self.run_dir), *continuing]

    def setup(self) -> WorkspaceDirs:
        """Every directory a conflict turn may read: the workspace repos plus the docs."""
        return self.call(resolve_workspace_dirs)

    def start(self, loop: SettleLoop | None = None) -> Continue:
        """Take the workspace's settle lock, or wait for the run that holds it."""
        taken = self.call(take_lock, self.workspace, self.run_dir.name)
        if not taken.held:
            return Continue(taken, self.start, loop=loop).because("lock busy: wait again")
        return Continue(taken, self.sweep, loop=loop or SettleLoop()).because("lock held: sweep")

    def sweep(self, loop: SettleLoop) -> Continue | Done:
        """Settle every delivery once, then resolve a conflict, ask a question or report."""
        found = self.call(
            sweep_deliveries,
            launch=self.launch,
            own_runs=self._own,
            blocked=loop.blocked,
            answers=loop.answers,
        )
        merged = loop.model_copy(
            update={
                "lines": merged_lines(loop.lines, found.lines),
                "order": list(dict.fromkeys([*loop.order, *found.order])),
                "conflicts": found.conflicts,
            }
        )
        if found.conflicts:
            return Continue(found, self.resolve, loop=merged).because("conflicts to resolve")
        if found.gates and not self.launch:
            key, question = next(iter(found.gates.items()))
            return self._ask(question, key, merged)
        report = self.call(write_report, run_dir=str(self.run_dir), workspace=self.workspace, lines=merged.lines, order=merged.order)
        self.call(release_lock, self.workspace, self.run_dir.name)
        return Done(report).because("report written")

    @churn_detector(max=3, key=_first_conflict)
    def resolve(self, loop: SettleLoop) -> Continue:
        """Run one agent turn on the first conflict, then sweep again."""
        conflict = loop.conflicts[0]
        self.logger.info("resolving %s in %s", conflict.branch, conflict.repo, extra={"activity": True})
        try:
            result = self.agent(
                "settle/prompts/resolve-replay.md",
                returns=MergeFixResult,
                power="high",
                timeout=self._turn_s,
                deadline=self._turn_s,
                silence=SILENCE_S,
                profile=owner_profile("ci"),
                cwd=conflict.tree,
                add_dirs=list(self.ctx.dirs),
                args={
                    "branch": conflict.branch,
                    "repo": conflict.repo,
                    "onto": conflict.onto,
                    "files": conflict.files,
                    "answer": conflict.answer,
                    "result_schema": schema_block(MergeFixResult),
                },
            )
        except AgentTimeout as exc:
            self.logger.info("the turn on %s was cut: %s", conflict.branch, exc)
            return Continue(None, self.sweep, loop=loop).because("the turn was cut")
        return Continue(result, self.sweep, loop=loop).because("sweep again after the turn")

    def operator(self, question: str, state: str, value: SettleLoop) -> Continue:
        """A conflict the turns left open: a launch reads it as asked, any other run asks through Resolve."""
        key = _first_conflict(value)
        if self.launch:
            return Continue(None, self.sweep, loop=value.model_copy(update={"blocked": [*value.blocked, key]})).because(
                "a launch does not wait for the answer"
            )
        return self._ask(question, key, value)

    def _ask(self, question: str, key: str, loop: SettleLoop) -> Continue:
        self.call(release_lock, self.workspace, self.run_dir.name)
        answer = self.handoff(Resolve, ask=question)
        answers = {**loop.answers, key: answer}
        return Continue(None, self.start, loop=loop.model_copy(update={"answers": answers})).because("answered")


__all__ = ["Settle", "merged_lines"]
