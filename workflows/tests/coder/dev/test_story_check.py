"""The repository checks of a lap: what each run judges, and what a refusal becomes."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from workhorse.pyflow import WorkflowFailed
from workhorse.testing import make_git_repo

from workhorse_workflows.coder.dev import story_check
from workhorse_workflows.coder.dev.story_check import check_repositories

LOG = logging.getLogger("test")


class Checks:
    """A `failing_checks` that records what it was asked to judge and answers one canned list."""

    def __init__(self) -> None:
        self.calls: list[tuple[Path, str, tuple[str, ...]]] = []
        self.refused: list[tuple[str, str]] = []

    def __call__(self, root: Path, since: str, pathspecs: tuple[str, ...] = ()) -> list[tuple[str, str]]:
        self.calls.append((root, since, pathspecs))
        return self.refused


@pytest.fixture
def checks(monkeypatch: pytest.MonkeyPatch) -> Checks:
    stand_in = Checks()
    monkeypatch.setattr(story_check, "failing_checks", stand_in)
    return stand_in


@pytest.fixture
def code(tmp_path: Path, git: Callable[..., subprocess.CompletedProcess]) -> Path:
    root = make_git_repo(tmp_path / "acme")
    git(root, "branch", "-M", "main")
    git(root, "checkout", "-qb", "story/S-1")
    return root


def _commit(root: Path, git: Callable[..., subprocess.CompletedProcess], name: str, story: str) -> None:
    (root / name).write_text("x\n", encoding="utf-8")
    git(root, "add", name)
    git(root, "commit", "-qm", f"feat: {name}\n\nStory: {story}")


def test_the_checks_judge_the_whole_story_once_per_repository(
    code: Path, git: Callable[..., subprocess.CompletedProcess], checks: Checks
) -> None:
    start = git(code, "rev-parse", "HEAD").stdout.strip()
    (code / "api").mkdir()
    _commit(code, git, "a.txt", "S-1")
    _commit(code, git, "b.txt", "S-1")
    checks.refused = [("make lint", "a.txt is wrong")]

    found = check_repositories(LOG, [str(code), str(code / "api")], story_id="S-1")

    assert checks.calls == [(code, start, ())]
    assert [(report.command, report.output, report.cwd) for report in found] == [("make lint", "a.txt is wrong", str(code))]


def test_on_a_shared_trunk_the_checks_judge_only_the_storys_files(
    code: Path, git: Callable[..., subprocess.CompletedProcess], checks: Checks
) -> None:
    git(code, "checkout", "-q", "main")
    _commit(code, git, "a.txt", "S-1")
    _commit(code, git, "b.txt", "S-2")

    assert check_repositories(LOG, [str(code)], story_id="S-1") == []
    assert checks.calls[0][2] == ("a.txt",)


def test_a_repository_the_story_left_alone_runs_no_check(code: Path, checks: Checks) -> None:
    assert check_repositories(LOG, [str(code)], story_id="S-1") == []
    assert checks.calls == []


def test_checks_that_give_no_verdict_stop_the_run(
    code: Path, git: Callable[..., subprocess.CompletedProcess], monkeypatch: pytest.MonkeyPatch
) -> None:
    def _unread(*args: object) -> list[tuple[str, str]]:
        raise RuntimeError("agents.yml does not parse")

    monkeypatch.setattr(story_check, "failing_checks", _unread)
    _commit(code, git, "a.txt", "S-1")
    with pytest.raises(WorkflowFailed, match="agents.yml does not parse"):
        check_repositories(LOG, [str(code)], story_id="S-1")
