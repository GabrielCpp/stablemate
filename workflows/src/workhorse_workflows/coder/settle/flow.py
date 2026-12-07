"""`settle`: keep every delivered branch current with what it was built on, and clear away the finished ones."""
from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import PositiveInt
from workhorse.pyflow import AgentTimeout, Await, Continue, Done, Workflow
from workhorse_workflows.coder.fix_ci import FixCi
from workhorse_workflows.coder.settle.nodes import (
    ask_conflict,
    clear_ci,
    consume_gate,
    release_lock,
    sweep_deliveries,
    take_lock,
    write_report,
)
from workhorse_workflows.coder.settle.sweep import key_of
from workhorse_workflows.coder.shared import paths
from workhorse_workflows.coder.shared.owner import SILENCE_S, TURN_MINUTES, owner_profile, turn_seconds
from workhorse_workflows.coder.shared.schemas.pr import MergeFixResult
from workhorse_workflows.coder.shared.schemas.settle import CiTarget, SettleLoop
from workhorse_workflows.coder.shared.schemas.story import WorkspaceDirs
from workhorse_workflows.coder.shared.story import resolve_workspace_dirs
from workhorse_workflows.kit.schema import schema_block

MAX_ROUNDS = 3
KEPT = ("caught up", "landed", "retired")


def merged_lines(old: dict[str, str], new: dict[str, str]) -> dict[str, str]:
    """*old* with each line of *new* over it, except that a plain `open` never replaces a catch-up or a landing of the same pass."""
    out = dict(old)
    for branch, line in new.items():
        if line.startswith("open") and out.get(branch, "").startswith(KEPT):
            continue
        out[branch] = line
    return out


class Settle(Workflow):
    """Take the workspace's settle lock, sweep every delivery, resolve what conflicts, then report."""

    launch: bool = False
    own_runs: list[str] = []
    operator_mode: Literal["auto", "human", "operator"] = "auto"
    turn_minutes: PositiveInt = TURN_MINUTES

    injects: ClassVar[tuple[str, ...]] = paths.AMBIENT

    ENGINE_WORKTREE: ClassVar[bool] = False

    max_transitions: ClassVar[int] = 4000

    @property
    def _turn_s(self) -> float:
        return turn_seconds(self.turn_minutes)

    @property
    def _own(self) -> list[str]:
        return [str(self.run_dir), *self.own_runs]

    def setup(self) -> WorkspaceDirs:
        """Every directory a conflict turn may read: the workspace repos plus the docs."""
        return self.call(resolve_workspace_dirs)

    def start(self, loop: SettleLoop | None = None) -> Continue:
        """Take the workspace's settle lock, or wait for the run that holds it."""
        taken = self.call(take_lock, self.workspace, self.run_dir.name)
        if not taken.held:
            return Continue(taken, self.start, loop=loop).because("lock busy: wait again")
        return Continue(taken, self.sweep, loop=loop or SettleLoop()).because("lock held: sweep")

    def sweep(self, loop: SettleLoop) -> Continue:
        """Settle every delivery once and keep what is left for an agent or a later step."""
        found = self.call(
            sweep_deliveries,
            launch=self.launch,
            own_runs=self._own,
            blocked=loop.blocked,
        )
        merged = loop.model_copy(
            update={
                "lines": merged_lines(loop.lines, found.lines),
                "order": list(dict.fromkeys([*loop.order, *found.order])),
                "gates": found.gates,
                "pushed": _union(loop.pushed, found.pushed),
                "conflicts": found.conflicts,
            }
        )
        if found.conflicts:
            return Continue(found, self.resolve, loop=merged).because("conflicts to resolve")
        return Continue(found, self.ci, loop=merged).because("no conflict left")

    def resolve(self, loop: SettleLoop) -> Continue:
        """Run one agent turn on the first conflict, or ask when it stays blocked."""
        if not loop.conflicts:
            return Continue(None, self.sweep, loop=loop.model_copy(update={"round": loop.round + 1})).because(
                "sweep again after the turns"
            )
        conflict, rest = loop.conflicts[0], loop.conflicts[1:]
        blocked = list(loop.blocked)
        notes = ""
        status = "blocked"
        if loop.round < MAX_ROUNDS:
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
                status, notes = result.status, result.notes
            except AgentTimeout as exc:
                notes = f"The turn was cut: {exc}"
        else:
            notes = "the turns did not settle it"
        if status == "fixed" and conflict.gate:
            self.call(consume_gate, conflict.gate)
        if status != "fixed":
            blocked.append(key_of(conflict.branch, conflict.repo))
            if not self.launch:
                self.call(ask_conflict, self.workspace, conflict.branch, conflict.repo, conflict.files, notes)
        update = {"conflicts": rest, "blocked": blocked}
        return Continue(None, self.resolve, loop=loop.model_copy(update=update)).because("next conflict")

    def ci(self, loop: SettleLoop) -> Continue:
        """Hand each pushed branch to the CI repair flow, or only say its CI runs on a launch."""
        if not loop.pushed:
            return Continue(None, self.finish, loop=loop).because("no push to follow in CI")
        if self.launch:
            lines = dict(loop.lines)
            for target in loop.pushed:
                if not lines.get(target.branch, "").startswith(("asked", "waiting")):
                    lines[target.branch] = "CI running"
            return Continue(None, self.finish, loop=loop.model_copy(update={"lines": lines, "pushed": []})).because(
                "launch does not wait for CI"
            )
        target, rest = loop.pushed[0], loop.pushed[1:]
        checked = self.handoff(
            FixCi,
            repo=target.repo,
            branch=target.branch,
            operator_mode=self.operator_mode,
            turn_minutes=self.turn_minutes,
        )
        lines = dict(loop.lines)
        if checked.status in ("passed", "unavailable"):
            self.call(clear_ci, targets=[target])
        else:
            lines[target.branch] = f"waiting: CI {checked.status} in {target.repo}"
        return Continue(
            checked, self.ci, loop=loop.model_copy(update={"lines": lines, "pushed": rest})
        ).because("next pushed branch")

    def finish(self, loop: SettleLoop) -> Continue | Await | Done:
        """Write the report, release the lock, and wait on the first open question unless this is a launch."""
        report = self.call(
            write_report,
            run_dir=str(self.run_dir),
            workspace=self.workspace,
            lines=loop.lines,
            order=loop.order,
            gates=loop.gates,
        )
        self.call(release_lock, self.workspace, self.run_dir.name)
        if self.launch or not loop.gates:
            return Done(report).because("report written")
        return Await(loop.gates[0], "", self.start).because("a question waits for you")


def _union(old: list[CiTarget], new: list[CiTarget]) -> list[CiTarget]:
    seen = {(item.branch, item.repo): item for item in [*old, *new]}
    return list(seen.values())


__all__ = ["Settle", "merged_lines"]
