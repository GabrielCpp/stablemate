"""One pass over a workspace's deliveries: hold what must wait, catch up what is open, retire what is finished."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from workhorse._vendor.stablemate_core import config as core_config, worktree
from workhorse_workflows.coder.settle import catching, holds, remote, retiring
from workhorse_workflows.coder.settle.deliveries import Delivery, Leg, collect
from workhorse_workflows.coder.run_branch import base_branch
from workhorse_workflows.coder.run_branch.branch import book_worktree, resolve_trunk
from workhorse_workflows.coder.run_branch.record import read_record, update_record
from workhorse_workflows.coder.shared.schemas.settle import Conflict, SweepResult

DECLINED = re.compile(r"\b(no|not|don'?t|dont|skip)\b", re.IGNORECASE)


def key_of(branch: str, repo: str) -> str:
    """The name a conflict of *branch* in *repo* goes by."""
    return f"{branch}|{repo}"


def question_key(kind: str, branch: str) -> str:
    """The name the *kind* question about *branch* goes by."""
    return f"{kind}|{branch}"


def _commit_time(folder: Path, ref: str) -> int:
    done = worktree.git(folder, "log", "-1", "--format=%ct", ref)
    try:
        return int(done.stdout.strip()) if done is not None and done.returncode == 0 else 0
    except ValueError:
        return 0


@dataclass
class Sweep:
    """The state of one pass: what each delivery's line says and what is left for an agent or a later step."""

    logger: logging.Logger
    workspace: str
    launch: bool
    own_runs: set[str]
    blocked: set[str]
    answers: dict[str, str]
    items: dict[str, Delivery] = field(default_factory=dict)
    lines: dict[str, str] = field(default_factory=dict)
    waiting: set[str] = field(default_factory=set)
    conflicts: list[Conflict] = field(default_factory=list)
    gates: dict[str, str] = field(default_factory=dict)

    def say(self, item: Delivery, line: str) -> None:
        """Set *item*'s line, and mark it waiting when the line says it is."""
        self.lines[item.branch] = line
        if line.startswith(("waiting", "asked", "unread")):
            self.waiting.add(item.branch)

    def question(self, kind: str, item: Delivery, line: str) -> str | None:
        """The answer to the *kind* question on *item*, or none when nobody has answered it: it then joins the open ones."""
        key = question_key(kind, item.branch)
        if key in self.answers:
            return self.answers[key]
        self.gates[key] = f"{item.branch} asked: {line}"
        return None

    def conflict(self, item: Delivery, leg: Leg, caught: catching.Caught) -> str:
        """Record a replay that stopped; the `asked` line when it is left to the operator, else empty and the conflict is for an agent."""
        key = key_of(item.branch, leg.name)
        if key in self.blocked:
            return f"asked: {leg.name} conflict in {', '.join(caught.files)}"
        self.conflicts.append(
            Conflict(
                branch=item.branch,
                repo=leg.name,
                tree=str(caught.tree),
                files=caught.files,
                onto=caught.onto,
                answer=self.answers.get(key, ""),
            )
        )
        return ""

    def hold(self, item: Delivery) -> str:
        """The line that says why *item* is left alone, in the order the manual states, or nothing."""
        own = bool(item.runs & self.own_runs)
        reason = "" if own else holds.run_hold(item, self.own_runs) or holds.work_hold(item)
        if reason:
            return f"waiting: {reason}"
        if item.parent in self.waiting:
            return f"waiting on {item.parent}"
        reason = holds.rebase_hold(item)
        return f"waiting: {reason}" if reason else ""

    def book_note(self, item: Delivery) -> str:
        """The R11 warning when *item*'s code changed after its book last did."""
        tree = book_worktree(item.branch)
        top = core_config.artifacts_toplevel()
        if tree is None or top is None:
            return ""
        book = _commit_time(top, item.branch)
        code = max((_commit_time(leg.folder, item.branch) for leg in item.legs), default=0)
        return f", book older than code: {tree}" if code > book else ""

    def open_one(self, item: Delivery) -> None:
        """Catch every open leg of *item* up and say what came of it."""
        outcomes: list[tuple[Leg, catching.Caught]] = []
        parent = self.items.get(item.parent)
        for leg in item.legs:
            if leg.pr.state != "open":
                continue
            try:
                caught = catching.catch_up(self.logger, item, leg, parent)
            except RuntimeError as exc:
                self.say(item, f"waiting: {exc}")
                return
            outcomes.append((leg, caught))
        asked = ""
        for leg, caught in outcomes:
            if caught.kind == "conflict":
                asked = asked or self.conflict(item, leg, caught)
        kinds = {caught.kind for _, caught in outcomes}
        note = self.book_note(item)
        if asked:
            self.say(item, asked)
        elif "conflict" in kinds:
            self.lines[item.branch] = "open"
        elif "moved" in kinds:
            self.say(item, "waiting: GitHub moved")
        elif "held" in kinds:
            self.say(item, f"waiting: {next(c.reason for _, c in outcomes if c.kind == 'held')}")
        elif "caught" in kinds:
            self.say(item, f"caught up on {next(c.label for _, c in outcomes if c.kind == 'caught')}{note}")
        else:
            states = {leg.pr.state for leg in item.legs if leg.pr.state != "none"}
            if len(states) > 1:
                self.say(item, ", ".join(f"{leg.name} {leg.pr.state}" for leg in item.legs if leg.pr.state != "none") + note)
            else:
                self.say(item, "open" + note)

    def pointed(self, item: Delivery) -> bool:
        """Settle R9 for a child of a closed parent: ask, and act on the answer. True when *item* is done for this pass."""
        parent = self.items.get(item.parent)
        if parent is None or set(parent.states()) != {"closed"}:
            return False
        answer = self.question("point", item, "point at main or close?")
        if answer is None:
            self.say(item, "asked: point at main or close?")
            return True
        if "close" in answer.lower():
            for leg in item.legs:
                remote.edit_pr(leg.folder, item.branch, close=True)
            self.say(item, "closed")
            return True
        for leg in item.legs:
            trunk = resolve_trunk(leg.folder)
            base_branch.fetch(leg.folder, trunk)
            onto = f"origin/{trunk}" if base_branch.rev(leg.folder, f"origin/{trunk}") else trunk
            base = worktree.git(leg.folder, "merge-base", item.branch, onto)
            fork = base.stdout.strip() if base is not None and base.returncode == 0 else None
            update_record(leg.folder, item.branch, parent="", fork=fork)
            leg.record = read_record(leg.folder, item.branch)
        return False

    def retire(self, item: Delivery, states: set[str]) -> None:
        """Clear away *item*, which has no open pull request."""
        if states == {"closed"}:
            retiring.remove_worktrees(item)
            self.say(item, "retired, closed")
            return
        land = True
        if states != {"merged"}:
            answer = self.question("land", item, "land its book?")
            if answer is None:
                self.say(item, "asked: land its book?")
                return
            land = not DECLINED.search(answer)
        held = retiring.checked_out(item)
        if held:
            self.say(item, f"waiting: {held} has {item.branch} checked out")
            return
        why = retiring.point_children(item, list(self.items.values()))
        if why:
            self.say(item, f"waiting: {why}")
            return
        top = core_config.artifacts_toplevel()
        if land:
            folded = self.fold_target(item) if states == {"merged"} else ""
            if folded:
                why = retiring.fold_book(self.logger, item, folded)
                conflicts: list[Conflict] = []
            else:
                why, conflicts = retiring.land_book(self.logger, item)
            if conflicts:
                self.book_conflict(item, conflicts[0])
                return
            if why:
                self.say(item, f"waiting: {why}")
                return
        retiring.remove_worktrees(item)
        retiring.remove_branches(item)
        self.say(item, "landed and retired" if land and top is not None else "retired")

    def fold_target(self, item: Delivery) -> str:
        """The parent branch *item* merged into, when its book can fold into that branch's book."""
        top = core_config.artifacts_toplevel()
        for leg in item.legs:
            base = leg.pr.base
            if leg.pr.state == "merged" and base and base != resolve_trunk(leg.folder) and top is not None:
                if worktree.git(top, "rev-parse", "--verify", "--quiet", f"refs/heads/{base}") is not None and base_branch.rev(top, base):
                    return base
        return ""

    def book_conflict(self, item: Delivery, found: Conflict) -> None:
        """Handle a conflict replaying the book as one in a code repository."""
        key = key_of(item.branch, found.repo)
        if key in self.blocked:
            self.say(item, f"asked: {found.repo} conflict in {', '.join(found.files)}")
            return
        found.answer = self.answers.get(key, "")
        self.conflicts.append(found)
        self.lines[item.branch] = "waiting: the book replay is being resolved"

    def one(self, item: Delivery) -> None:
        """Settle one delivery."""
        if item.error:
            self.say(item, f"unread: {item.error}")
            return
        line = self.hold(item)
        if line:
            self.say(item, line)
            return
        states = set(item.states())
        if "open" in states:
            if not self.pointed(item):
                self.open_one(item)
            return
        self.retire(item, states)

    def run(self, found: list[Delivery]) -> SweepResult:
        """Settle every delivery of *found*, parents first."""
        self.items = {item.branch: item for item in found}
        for item in found:
            self.one(item)
        return SweepResult(
            lines=self.lines,
            order=[item.branch for item in found],
            conflicts=self.conflicts,
            gates=self.gates,
        )


def sweep(
    logger: logging.Logger,
    repo_dir: str,
    workspace: str,
    launch: bool,
    own_runs: list[str],
    blocked: list[str],
    answers: dict[str, str],
) -> SweepResult:
    """One pass over every delivery of *workspace*."""
    made = Sweep(logger, workspace, launch, set(own_runs), set(blocked), answers)
    return made.run(collect(repo_dir, workspace))


__all__ = ["Sweep", "key_of", "question_key", "sweep"]
