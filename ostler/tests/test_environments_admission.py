"""Admission, the label sweep after `down` and the attestation switch of the docker commands."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
from test_environments import FakeDocker, RunningDocker, _compose_calls, _downs, _repo

from ostler.environments import admission, commands, process, projects, runtime


class LeftoverDocker(FakeDocker):
    def __call__(self, argv: Sequence[str], *, capture: bool | str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        outcome = super().__call__(argv, capture=capture, stdin=stdin)
        args = list(argv)
        if args[:3] == ["docker", "ps", "--all"]:
            return subprocess.CompletedProcess(args, 0, "orphan1\n", "")
        if args[:3] == ["docker", "network", "ls"]:
            return subprocess.CompletedProcess(args, 0, "net1\n", "")
        return outcome


def test_down_removes_what_the_project_label_still_owns_after_compose_is_done(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    docker = LeftoverDocker()
    commands.cmd_up(root, ["web"], copy_name="story-1", runner=docker)
    outcome = commands.cmd_down(root, copy_name="story-1", runner=docker)
    assert outcome.ok
    removals = [call for call in docker.calls if call[:2] in (["docker", "rm"], ["docker", "network"]) and "rm" in call]
    assert removals == [["docker", "rm", "--force", "orphan1"], ["docker", "network", "rm", "net1"]]
    label = "label=com.docker.compose.project=acme-story-1"
    assert all(label in call for call in docker.calls if call[:3] in (["docker", "ps", "--all"], ["docker", "network", "ls"]))
    assert docker.calls.index(_downs(docker)[-1]) < docker.calls.index(removals[0])


def test_admit_waits_for_room_beside_another_copy_and_refuses_when_none_comes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(admission.BUDGET_ENV, "60")
    held = {"calls": 0}

    def docker(argv: Sequence[str], *, capture: bool | str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        held["calls"] += 1
        busy = held["calls"] < 3
        return subprocess.CompletedProcess(list(argv), 0, "other\n" * 50 if busy else "", "")

    slept: list[float] = []
    assert admission.admit("mine", 50, wait_seconds=100, runner=docker, sleep=slept.append, monotonic=lambda: len(slept) * 10.0) == ""
    assert slept == [admission.ADMISSION_POLL, admission.ADMISSION_POLL]

    def always_busy(argv: Sequence[str], *, capture: bool | str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(list(argv), 0, "other\n" * 50, "")

    slept.clear()
    said = admission.admit("mine", 50, wait_seconds=25, runner=always_busy, sleep=slept.append, monotonic=lambda: len(slept) * 10.0)
    assert "mine needs 50 containers" in said and "other (50)" in said and admission.BUDGET_ENV in said
    assert admission.admit("mine", 500, wait_seconds=0, runner=lambda *a, **k: subprocess.CompletedProcess([], 0, "", "")) == ""


def test_up_refuses_a_second_copy_that_does_not_fit_beside_a_running_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(admission.BUDGET_ENV, "1")
    root = _repo(tmp_path)
    class Idle(FakeDocker):
        def __call__(self, argv: Sequence[str], *, capture: bool | str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
            if list(argv)[:3] == ["docker", "compose", "ls"]:
                self.calls.append(list(argv))
                return subprocess.CompletedProcess(list(argv), 0, "[]", "")
            return super().__call__(argv, capture=capture, stdin=stdin)

    docker = Idle(ps="other\n" * 5)
    outcome = commands.cmd_up(root, ["web"], copy_name="story-1", wait_seconds=0, runner=docker)
    assert not outcome.ok
    assert "no room for story-1" in outcome.message and "other (5)" in outcome.message
    assert not [call for call in _compose_calls(docker) if "up" in call]


def test_docker_commands_run_with_build_attestations_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BUILDX_NO_DEFAULT_ATTESTATIONS", raising=False)
    outcome = runtime.run_command(["sh", "-c", "echo $BUILDX_NO_DEFAULT_ATTESTATIONS"], capture=True)
    assert outcome.stdout.strip() == "1"
    assert process.docker_env()["BUILDX_NO_DEFAULT_ATTESTATIONS"] == "1"


def test_a_project_with_exited_and_running_containers_is_running() -> None:
    states = projects.project_states(RunningDocker(["acme-busy"]))
    assert states.of("acme-busy") == "running"
    assert states.of("acme-gone") == "stopped"
    assert projects.project_states(FakeDocker()).projects["acme-story-1"] == "exited(3), running(5)"
