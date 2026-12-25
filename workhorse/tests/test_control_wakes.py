"""A live run answers a control request at once, whatever its state is doing, and acts on it where the page says."""

from __future__ import annotations

import json
import os
import signal
from pathlib import Path

import pytest

from _live_run import LiveRun, alive, gone
from workhorse import control
from workhorse.control import Request

BOUNDARY = Request(action="reload", at_boundary=True)


def test_a_node_blocked_on_a_child_answers_and_the_held_reload_acts_at_the_boundary(tmp_path: Path) -> None:
    with LiveRun(tmp_path, "block") as run:
        shell, sleeper, _ = (int(word) for word in run.ready())

        assert control.send(run.run_dir, Request(action="status"))["state"] == "start"
        assert control.send(run.run_dir, BOUNDARY) == {"ok": True, "cut": False}
        assert all(control.listening(run.run_dir) for _ in range(control.BACKLOG * 2))
        assert control.send(run.run_dir, Request(action="questions")) == {"ok": True, "questions": []}
        assert control.send(run.run_dir, Request(action="answer", body="go"))["ok"] is False
        assert "error" in control.send(run.run_dir, Request(action="quiesce"))
        assert alive(shell) and alive(sleeper)

        os.kill(sleeper, signal.SIGKILL)
        assert run.ready() == ["after", "1"]
        assert run.ends() == 0
        assert "re-entering 'after'" in run.log
        assert (tmp_path / "block.takes").read_text() == "1"
        assert not (run.run_dir / control.SOCKET_FILE).exists()


@pytest.mark.parametrize("flow", ["block", "parent"])
def test_a_reload_cuts_a_blocked_node_ends_its_children_and_spares_its_job(tmp_path: Path, flow: str) -> None:
    with LiveRun(tmp_path, flow) as run:
        shell, sleeper, supervisor = (int(word) for word in run.ready())

        assert control.send(run.run_dir, Request(action="reload")) == {"ok": True, "cut": True}
        assert run.ready() == ["again"]
        assert not alive(shell) and not alive(sleeper)
        assert alive(supervisor)
        assert run.ready() == ["after", "1"]
        assert run.ends() == 0


def test_a_stop_ends_a_blocked_node_with_its_children_and_its_job(tmp_path: Path) -> None:
    with LiveRun(tmp_path, "block") as run:
        pids = [int(word) for word in run.ready()]

        assert control.send(run.run_dir, Request(action="stop")) == {"ok": True, "action": "stop"}
        assert run.ends() == 130
        assert gone(*pids)
        last = json.loads((run.run_dir / "events.jsonl").read_text().splitlines()[-1])
        assert (last["phase"], last["error"]) == ("interrupted", "stop command")


def test_a_core_reload_cuts_a_node_and_hands_the_held_requests_to_the_new_process(tmp_path: Path) -> None:
    with LiveRun(tmp_path, "block") as run:
        run.ready()
        assert control.send(run.run_dir, BOUNDARY)["ok"] is True

        assert control.send(run.run_dir, Request(action="reload", core=True)) == {"ok": True, "cut": True}
        assert run.ready() == ["again"]
        assert "re-executing" in run.log
        assert run.log.count("reload → requested; re-entering at 'start'") == 1
        assert not (run.run_dir / "control.held.json").exists()
        assert run.ready() == ["after", "1"]
        assert run.ends() == 0


@pytest.mark.parametrize("flow", ["swallow", "fail"])
def test_a_node_that_swallows_or_replaces_the_cut_is_cut_all_the_same(tmp_path: Path, flow: str) -> None:
    with LiveRun(tmp_path, flow) as run:
        assert run.ready() == ["trying"]
        assert control.send(run.run_dir, Request(action="reload"))["cut"] is True
        assert run.ready() == ["again"]
        assert run.ends() == 0


def test_a_states_own_code_answers_and_is_cut_at_its_next_node(tmp_path: Path) -> None:
    with LiveRun(tmp_path, "own") as run:
        assert run.ready() == ["busy"]
        assert control.send(run.run_dir, Request(action="reload"))["cut"] is True
        assert control.send(run.run_dir, Request(action="status"))["state"] == "start"
        assert (tmp_path / "own.takes").read_text() == "1"

        (tmp_path / "go").write_text("")
        assert run.ready() == ["short", "1"]
        assert run.ends() == 0
        assert (tmp_path / "own.takes").read_text() == "2"


def test_a_stop_ends_a_states_own_code(tmp_path: Path) -> None:
    with LiveRun(tmp_path, "own") as run:
        run.ready()
        assert control.send(run.run_dir, Request(action="stop"))["ok"] is True
        assert run.ends() == 130


@pytest.mark.parametrize(("action", "code"), [("reload", 0), ("stop", 130)])
def test_a_turn_stuck_in_the_middle_of_a_line_is_cut(tmp_path: Path, action: str, code: int) -> None:
    with LiveRun(tmp_path, "turn") as run:
        agent = int(run.ready()[0])
        assert control.send(run.run_dir, Request(action="status"))["state"] == "start"
        assert control.send(run.run_dir, Request(action=action))["ok"] is True
        assert run.ends() == code
        assert gone(agent)
