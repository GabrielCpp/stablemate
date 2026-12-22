"""The `settle` flow: its lock, the agent turn on a conflict, the question it leaves and the launch's report."""
from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar
from unittest.mock import patch

from _answering import Operator
from _milestones import write_launch_milestone
from _settled import Github
from _stacked import Git, _beat, _commit
from workhorse.gates import apply_answer, status_of
from workhorse.pyflow import Done, Workflow, park as pyflow_park
from workhorse.pyflow.engine import RunEnv
from workhorse_workflows.coder.story_line import Coder

from workhorse_workflows.coder.settle import lock, nodes
from workhorse_workflows.coder.settle.flow import Settle
from workhorse_workflows.coder.run_branch import record, base_branch
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.launch.rule import check_launch
from workhorse_workflows.coder.work_item.value import WorkspaceDirs
from workhorse_workflows.coder.work_item.story import resolve_workspace_dirs
from workhorse_workflows.coder.run_branch.branch import book_worktree
from workhorse_workflows.kit.worktrees import has_branch

A = "story/A"
B = "story/B"


class Turn:
    """The scripted agent: the conflict turn answers with a status and records what it was handed."""

    def __init__(self, status: str = "blocked", notes: str = "needs a product choice") -> None:
        self.status = status
        self.notes = notes
        self.calls: list[dict[str, Any]] = []

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        self.calls.append({"prompt": node.prompt, "cwd": node.cwd, **ctx.as_dict()})
        return "(scripted)", {"status": self.status, "notes": self.notes}


def _clash(world, github: Github, git: Git) -> dict[str, Path]:
    world.ship(A)
    trees = world.ship(B, base=A)
    _commit(git, trees["api"], "clash.txt", "branch\n")
    git(trees["api"], "push", "-q", "origin", B)
    world.sync(B)
    world.trunk_moves("clash.txt", "main\n")
    world.merged(A)
    return trees


def test_a_conflict_the_turns_leave_open_asks_through_resolve_and_the_answer_reaches_the_next_turn(
    world, github: Github, git: Git, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    trees = _clash(world, github, git)
    turn = Turn()
    seen: dict[str, Any] = {}

    def operator(path: Path, **_kwargs: Any) -> None:
        seen["gate"] = path.read_text(encoding="utf-8")
        seen["turns"] = len(turn.calls)
        seen["open"] = base_branch.rebase_open(trees["api"])
        seen["lock"] = (lock.settle_dir("acme") / lock.LOCK).exists()
        turn.status = "fixed"
        path.write_text(apply_answer(path.read_text(encoding="utf-8"), "keep both"), encoding="utf-8")

    def agent(node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        if turn.status == "fixed":
            (trees["api"] / "clash.txt").write_text("both\n", encoding="utf-8")
            git(trees["api"], "add", "clash.txt")
        return turn(node, ctx, *args, **kwargs)

    run_env = env(name="settle")
    with patch.object(pyflow_park, "wait_for_answer", operator):
        drive_flow(Settle(operator_mode="operator"), run_env, agent)

    assert status_of(seen["gate"]) == "AWAITING_OPERATOR"
    assert f"resolve was entered 3 times for {B}|api and still came back" in seen["gate"]
    assert seen["turns"] == 3
    assert seen["open"] is True
    assert seen["lock"] is False
    assert [call["answer"] for call in turn.calls[:3]] == ["", "", ""]
    assert "keep both" in turn.calls[3]["answer"]
    assert len(turn.calls) == 4
    assert [call["cwd"] for call in turn.calls] == [str(trees["api"])] * 4
    assert turn.calls[0]["prompt"].endswith("resolve-replay.md")
    assert not base_branch.rebase_open(trees["api"])
    assert github.origin_tip(world.stack.api, B) == world.tip("api", B)
    report = (run_env.writer.run_dir / "settle-report.md").read_text(encoding="utf-8")
    assert f"{B} caught up on main" in report
    assert not (lock.settle_dir("acme") / lock.LOCK).exists()


def test_a_resolved_conflict_turn_continues_the_rebase_and_pushes(
    world, github: Github, git: Git, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    trees = _clash(world, github, git)

    def agent(node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        (trees["api"] / "clash.txt").write_text("merged\n", encoding="utf-8")
        git(trees["api"], "add", "clash.txt")
        return "(scripted)", {"status": "fixed", "notes": ""}

    run_env = env(name="settle")

    drive_flow(Settle(launch=True), run_env, agent)

    report = (run_env.writer.run_dir / "settle-report.md").read_text(encoding="utf-8")
    assert f"{B} caught up on main" in report
    assert not base_branch.rebase_open(trees["api"])
    assert (trees["api"] / "clash.txt").read_text(encoding="utf-8") == "merged\n"
    assert github.origin_tip(world.stack.api, B) == world.tip("api", B)


def test_a_launch_reads_a_conflict_the_turns_cannot_settle_as_asked_and_parks_nothing(
    world, github: Github, git: Git, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    trees = _clash(world, github, git)
    run_env = env(name="settle")
    turn = Turn()

    with patch.object(pyflow_park, "wait_for_answer", _never):
        found = drive_flow(Settle(launch=True), run_env, turn)

    report = (run_env.writer.run_dir / "settle-report.md").read_text(encoding="utf-8")
    assert f"{B} asked: api conflict in clash.txt" in report
    assert found.lines[B] == "asked: api conflict in clash.txt"
    assert len(turn.calls) == 3
    assert base_branch.rebase_open(trees["api"])
    assert not (lock.settle_dir("acme") / lock.LOCK).exists()


def test_a_point_question_answered_close_through_resolve_closes_the_child(
    world, github: Github, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    world.ship(A)
    world.ship(B, base=A)
    for repo in world.repos.values():
        github.close(repo, A)
    asked = Operator("close it")

    with patch.object(pyflow_park, "wait_for_answer", asked):
        found = drive_flow(Settle(operator_mode="operator"), env(name="settle"), Turn())

    assert len(asked.gates) == 1
    assert f"{B} asked: point at main or close?" in asked.gates[0]
    assert found.lines[B] == "closed"
    assert all(github.prs[(repo.name, B)].state == "closed" for repo in world.repos.values())


def test_settle_returns_one_line_per_branch(
    world, github: Github, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    world.ship(A)
    world.ship(B, base=A)

    found = drive_flow(Settle(launch=True), env(name="settle"), Turn())

    assert found.lines == {A: "open", B: "open"}
    assert found.order == [A, B]


def _never(path: Path, **_kwargs: Any) -> None:
    raise AssertionError(f"a launch parked on {path}")


def test_a_dead_lock_holder_is_taken_over(world) -> None:
    path = lock.settle_dir("acme") / lock.LOCK
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"pid": 2**22 + 7, "started": time.time(), "run": "coder-gone"}), encoding="utf-8")

    got = _take("coder-new")

    assert got.held is True
    assert json.loads(path.read_text(encoding="utf-8"))["run"] == "coder-new"


def test_a_live_lock_holder_makes_settle_wait_through_the_engine_primitive_every_five_seconds(world) -> None:
    path = lock.settle_dir("acme") / lock.LOCK
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"pid": os.getpid(), "started": time.time(), "run": "coder-first"}), encoding="utf-8")
    waits: list[dict[str, Any]] = []

    def waited(predicate, **kwargs):
        waits.append(kwargs)
        path.unlink()
        assert predicate() is True
        return None

    with patch.object(nodes.control, "wait_until", waited):
        got = _take("coder-second")

    assert got.held is True
    assert waits[0]["tick"] == 5.0
    assert json.loads(path.read_text(encoding="utf-8"))["run"] == "coder-second"


def test_a_live_lock_that_never_frees_is_not_held(world) -> None:
    path = lock.settle_dir("acme") / lock.LOCK
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"pid": os.getpid(), "started": time.time(), "run": "coder-first"}), encoding="utf-8")

    with patch.object(nodes.control, "wait_until", lambda predicate, **kwargs: None):
        got = _take("coder-second")

    assert got.held is False
    assert got.holder == "coder-first"


def _take(run: str) -> Any:
    import logging

    function = nodes.take_lock
    call = getattr(function, "fn", None) or getattr(function, "func", None) or function
    return call(logging.getLogger("test.settle"), "acme", run)


def test_the_flow_does_not_drive_a_branch_it_does_not_know(world, env, drive_flow) -> None:
    run_env = env(name="settle")

    drive_flow(Settle(), run_env, Turn())

    assert (run_env.writer.run_dir / "settle-report.md").read_text(encoding="utf-8") == ""
    assert book_worktree(A) is None
    assert not has_branch(world.stack.api, A)
    assert record.recorded_branches(world.stack.api) == []


class Stop(Exception):
    """Raised by the simulated operator to end a parked run once its question was read."""


def test_a_launch_stacked_on_a_waiting_parent_parks_with_the_report_line_as_its_question(
    world, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    write_launch_milestone(world.stack.api, "EPIC-1")
    trees = world.ship(A)
    (trees["web"] / "half-done.py").write_text("x\n", encoding="utf-8")
    seen: dict[str, str] = {}

    def operator(path: Path, **_kwargs: Any) -> None:
        seen["gate"] = path.read_text(encoding="utf-8")
        raise Stop

    with patch.object(pyflow_park, "wait_for_answer", operator):
        try:
            drive_flow(Coder(base_branch=A), env(), None)
        except Stop:
            pass

    assert f"{A} waiting: uncommitted files in web" in seen["gate"]
    assert status_of(seen["gate"]) == "AWAITING_OPERATOR"


def test_a_launch_continuing_its_own_run_logs_the_run_and_stage_it_continues(
    world, caplog
) -> None:
    from _stacked import CHILD, _launch

    run = world.stack.api.parent / "runs" / "coder-earlier"
    run.mkdir(parents=True)
    world.cut(CHILD, run=str(run))

    with caplog.at_level("INFO"):
        found = _launch(world.stack, run_dir=str(run.parent / "coder-now"))

    assert found.continuing == [str(run)]
    assert any(message.startswith("continuing run coder-earlier at ") for message in caplog.messages)


class Launcher(Workflow):
    """The start of a coder launch: the launch check, then the settle handoff."""

    injects: ClassVar[tuple[str, ...]] = story_folder.RUN_SETTINGS

    def setup(self) -> WorkspaceDirs:
        return self.call(resolve_workspace_dirs)

    def start(self) -> Done:
        self.call(
            check_launch, run_dir=str(self.run_dir), repo_dir=self.repo_dir or ""
        )
        return Done(self.handoff(Settle, launch=True))


def test_a_relaunch_of_a_stopped_run_that_left_files_is_not_held_on_its_own_branch(
    world, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], tmp_path: Path
) -> None:
    write_launch_milestone(world.stack.api, "EPIC-1")
    earlier = tmp_path / "runs" / "coder-earlier"
    trees = world.ship("milestone/MS-0001", run=str(earlier))
    _beat(earlier, pid=2**22, age=9999)
    (trees["api"] / "left.py").write_text("x\n", encoding="utf-8")
    stranger = tmp_path / "runs" / "coder-stranger"
    other = world.ship(B, run=str(stranger))
    _beat(stranger, pid=2**22, age=9999)
    (other["api"] / "left.py").write_text("x\n", encoding="utf-8")

    found = drive_flow(Launcher(), env(), None)

    assert found.lines["milestone/MS-0001"] == "open"
    assert found.lines[B] == "waiting: run coder-stranger left uncommitted files"
