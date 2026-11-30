"""`ostler env up` reports a copy up only once each of its run-once jobs has exited, and fails when one exits non-zero."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from pathlib import Path

from ostler.environments import commands
from test_environments import FakeDocker, _repo

JOB = "api-provision"


def _waits(docker: FakeDocker) -> list[list[str]]:
    return [call[call.index("wait"):] for call in docker.calls if "wait" in call]


class FailingJob(FakeDocker):
    def __call__(self, argv: Sequence[str], *, capture: bool, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        outcome = super().__call__(argv, capture=capture, stdin=stdin)
        return subprocess.CompletedProcess(outcome.args, 3, "3\n", "") if "wait" in outcome.args else outcome


def test_up_waits_for_a_job_nothing_needs_before_it_reports_the_copy_up(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    docker = FakeDocker()
    outcome = commands.cmd_up(root, ["api:provision"], copy_name="story-1", runner=docker)
    assert outcome.ok, outcome.message
    assert _waits(docker) == [["wait", JOB]]
    up = next(index for index, call in enumerate(docker.calls) if "up" in call)
    wait = next(index for index, call in enumerate(docker.calls) if "wait" in call)
    assert up < wait


def test_up_fails_when_a_job_exits_non_zero(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    outcome = commands.cmd_up(root, ["api:provision"], copy_name="story-1", runner=FailingJob())
    assert not outcome.ok
    assert "could not bring story-1 up (exit 3)" in outcome.message


def test_up_of_a_stack_with_no_job_waits_on_nothing(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    docker = FakeDocker()
    assert commands.cmd_up(root, ["api:db"], copy_name="story-1", runner=docker).ok
    assert _waits(docker) == []
