"""The declared checks run once, over a story that is proven and reviewed."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.coder.dev import story_check
from workhorse_workflows.coder.dev.gates import record_gates_passed
from workhorse_workflows.coder.run_branch.commit import message
from workhorse_workflows.coder.story_line import Coder
from workhorse_workflows.coder.work_item import Outcome, story_of
from workhorse_workflows.coder.work_item.story import prepare_story
from workhorse_workflows.kit import commit_paths
from coder.dev.conftest import CopyStandIn, copies
from coder.story_line.stubs import EPIC, _Agent, _StubFlow, _Sub

__all__ = ["copies"]

GATES = """services:
  app:
    path: .
    lint: "echo run >> $LEDGER; test ! -f red.txt || { echo 'links.go:1: undefined'; exit 1; }"
    test: "test ! -f red.txt || { echo 'links_test.go:9: want 400'; exit 1; }"
"""


class _RedOnce(_Sub):
    """A builder whose first build leaves both gates of the service red."""

    def _dev(self, child: _StubFlow) -> Outcome:
        built = super()._dev(child)
        red = self._tree(child) / "red.txt"
        if self.calls.count("Dev") == 1:
            red.write_text("red\n", encoding="utf-8")
        else:
            red.unlink()
        commit_paths(self._tree(child), message("fix", "app", "change the marker", story=story_of(child.work.item)), "red.txt")
        return built


@pytest.fixture
def ledger(
    epic: Callable[..., Path],
    write: Callable[[Path, str], Path],
    git: Callable[..., subprocess.CompletedProcess],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    """An epic of one story in a repository whose service declares two gates, and the file its lint writes a line to."""
    repo = epic()
    write(repo / "agents.yml", GATES)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "declare the gates")
    runs = tmp_path / "lint-runs"
    runs.touch()
    monkeypatch.setenv("LEDGER", str(runs))
    return runs


def test_a_story_that_needed_a_repair_is_linted_once(
    ledger: Path, repo: Path, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    sub = _Sub(repo, qa_statuses=["refix", "passed"]).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert len(sub.calls_to("Dev")) == 2, sub.calls
    assert ledger.read_text().splitlines() == ["run"]


def test_every_red_check_goes_back_in_one_report_and_no_second_review(
    ledger: Path, repo: Path, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A builder that hears of its red test only after it repaired the lint spends a second lap on it."""
    sub = _RedOnce(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert sub.calls == ["Dev", "Qa", "Review", "Dev", "Qa"], sub.calls
    lint, test = sub.calls_to("Dev")[1].work.problems
    assert lint.startswith("Gate: lint") and "undefined" in lint, lint
    assert test.startswith("Gate: test") and "want 400" in test, test


def test_a_copy_and_a_repository_check_go_back_to_the_builder(
    ledger: Path,
    repo: Path,
    copies: CopyStandIn,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A repository check reads committed work only, so a story left uncommitted would pass unread."""
    dirty: list[str] = []

    def failing(root: Path, since: str, pathspecs: tuple[str, ...] = ()) -> list[tuple[str, str]]:
        dirty.append(git(root, "status", "--porcelain").stdout)
        return [("make names", "links.go names a client")] if len(dirty) == 1 else []

    monkeypatch.setattr(story_check, "failing_checks", failing)
    copies.finds("api/links.go:1-9", str(repo))
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    copied, named = sub.calls_to("Dev")[1].work.problems
    assert "api/links.go:1-9" in copied and "links.go names a client" in named
    assert dirty == ["", ""]


class _RecordedGates(_Sub):
    def _dev(self, child: _StubFlow) -> Outcome:
        built = super()._dev(child)
        story = child.call(prepare_story, story_of(child.work.item), EPIC)
        record_gates_passed(child, story)
        return built


class _ReviewCommits(_RecordedGates):
    def _review(self, child: _StubFlow) -> Outcome:
        tree = self._tree(child)
        (tree / "review_note.py").write_text("x = 1\n", encoding="utf-8")
        commit_paths(tree, message("fix", "app", "review edit", story=story_of(child.work.item)), "review_note.py")
        return super()._review(child)


def test_close_skips_gates_when_dev_recorded_current_heads(
    ledger: Path, repo: Path, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _RecordedGates(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert ledger.read_text().splitlines() == []


def test_close_runs_gates_when_head_changes_after_dev_snapshot(
    ledger: Path, repo: Path, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _ReviewCommits(repo).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    assert ledger.read_text().splitlines() == ["run"]
