"""`ostler env up` reports a copy up only once each of its run-once jobs has exited, and fails when one exits non-zero."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from pathlib import Path

from ostler.environments import commands
from test_environments import SERVICES, FakeDocker, _file, _repo, _rewrite_stack

JOB = "api-provision"


def _waits(docker: FakeDocker) -> list[list[str]]:
    return [call for call in docker.calls if call[:2] == ["docker", "wait"]]


class FailingJob(FakeDocker):
    def __call__(self, argv: Sequence[str], *, capture: bool | str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        outcome = super().__call__(argv, capture=capture, stdin=stdin)
        return subprocess.CompletedProcess(outcome.args, 0, "3\n", "") if outcome.args[:2] == ["docker", "wait"] else outcome


def test_up_waits_for_a_job_even_after_compose_up_has_exited_its_container(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    docker = FakeDocker()
    outcome = commands.cmd_up(root, ["api:provision"], copy_name="story-1", runner=docker)
    assert outcome.ok, outcome.message
    assert _waits(docker) == [["docker", "wait", f"cid-{JOB}"]]
    up = next(index for index, call in enumerate(docker.calls) if "up" in call)
    wait = next(index for index, call in enumerate(docker.calls) if call[:2] == ["docker", "wait"])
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


def test_env_check_accepts_a_dockerfile_rendered_from_stack_files(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    (root / "web-app" / "Dockerfile").unlink()
    _file(root, f"{SERVICES}/web/stack/images/Dockerfile", "FROM scratch\n")
    _file(root, f"{SERVICES}/web/stack/services/web.yml.j2",
          "build:\n  context: {{ repo }}/web-app\n  dockerfile: {{ dir }}/Dockerfile\n")
    _rewrite_stack(root, "web", {
        "web": {"about": "the browser app", "define": "services/web.yml.j2",
                "needs": ["api:api", "api:provision"],
                "files": {"Dockerfile": "images/Dockerfile"}},
    })
    checked = commands.cmd_check(root, runner=FakeDocker())
    assert checked.ok, checked.message
    assert checked.data["build_problems"] == []

