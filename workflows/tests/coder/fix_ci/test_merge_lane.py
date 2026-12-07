"""The `fix_ci` ship lane: the merge, the merge turn that rebases a refused branch, and where it parks."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from _fix_ci import (
    BRANCH,
    GREEN,
    OWNER_NOTE,
    GitHub,
    Resolving,
    Turn,
    answers,
    merging,
    walk,
)
from workhorse.pyflow import Blueprint
from workhorse.pyflow import park as pyflow_park
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.coder.fix_ci import flow as fix_ci_flow
from workhorse_workflows.coder.fix_ci.flow import FixCi
from workhorse_workflows.coder.shared.schemas.pr import MergeFlagged


def test_without_a_base_the_lane_ends_on_ci_and_merges_nothing(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`fix-ci` on its own is a CI repair, not a ship."""
    merges: list[str] = []
    monkeypatch.setattr(fix_ci_flow, "merge_pr", merging(merges, {"yes": True}))

    result = drive_flow(FixCi(branch=BRANCH), env(), Turn())

    assert merges == [], merges
    assert result.status == "unavailable", result


def test_the_ship_lane_merges_once_every_repo_is_read(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A clean merge ends the lane with no merge turn."""
    merges: list[str] = []
    monkeypatch.setattr(fix_ci_flow, "merge_pr", merging(merges, {"yes": True}))
    turn = Turn()

    result = drive_flow(FixCi(branch=BRANCH, base="main"), env(), turn)

    assert merges == [BRANCH], merges
    assert turn.calls == [], turn.stems
    assert result.summary.startswith("merge merged"), result


def test_a_refused_merge_gets_a_merge_turn_and_ci_is_read_again_before_the_retry(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The rebased resolution leases on the fetched tip, and every repo is read before the retry."""
    github = GitHub(monkeypatch, runs=[GREEN])
    fetched = git(repos["api"], "rev-parse", "main").stdout.strip()
    git(repos["api"], "update-ref", f"refs/remotes/origin/{BRANCH}", fetched)
    monkeypatch.chdir(repos["api"])
    merges: list[str] = []
    landed = {"yes": False}
    monkeypatch.setattr(fix_ci_flow, "merge_pr", merging(merges, landed))
    turn = Resolving(landed, "fixed")
    run_env = env()

    result = drive_flow(FixCi(branch=BRANCH, base="main"), run_env, turn)

    assert turn.counts()["fix-merge"] == 1, turn.stems
    assert turn.calls[0]["ci_base"] == "main", turn.calls[0]
    assert merges == [BRANCH, BRANCH], merges
    assert walk(run_env) == ["api", "web"]
    assert github.leases == [fetched], github.leases
    assert result.summary.startswith("merge merged"), result


def test_a_merge_turn_that_cannot_decide_parks_instead_of_spending_the_budget(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One merge turn, then the operator, whose answer sends the lane back to the merge."""
    merges: list[str] = []
    landed = {"yes": False}
    monkeypatch.setattr(fix_ci_flow, "merge_pr", merging(merges, landed))
    turn = Turn("blocked")
    seen: list[tuple[Path, str]] = []

    def land() -> None:
        landed["yes"] = True

    with patch.object(pyflow_park, "wait_for_answer", answers(seen, land)):
        result = drive_flow(FixCi(branch=BRANCH, base="main"), env(), turn)

    assert turn.counts()["fix-merge"] == 1, turn.stems
    assert merges == [BRANCH, BRANCH], merges
    assert len(seen) == 1, seen
    assert OWNER_NOTE in seen[0][1], seen[0][1]
    assert result.summary.startswith("merge merged"), result


def test_a_cut_merge_turn_parks_without_flagging_the_merge(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    merges: list[str] = []
    landed = {"yes": False}
    flagged: list[str] = []
    monkeypatch.setattr(fix_ci_flow, "merge_pr", merging(merges, landed))

    @Blueprint("flag-test").node
    def flag_merge_failure(
        logger: Any,
        branch: str = "",
        base_branch: str = "main",
        attempts: str = "?",
        repo_dir: str = "",
    ) -> MergeFlagged:
        flagged.append(branch)
        return MergeFlagged()

    monkeypatch.setattr(fix_ci_flow, "flag_merge_failure", flag_merge_failure)
    turn = Turn(cut=("fix-merge",))
    seen: list[tuple[Path, str]] = []

    def land() -> None:
        landed["yes"] = True

    with patch.object(pyflow_park, "wait_for_answer", answers(seen, land)):
        result = drive_flow(FixCi(branch=BRANCH, base="main"), env(), turn)

    assert result.summary.startswith("merge merged"), result
    ((_, gate),) = seen
    assert "The merge turn ran out of its 3 h" in gate, gate
    assert flagged == [], flagged
    assert turn.counts()["fix-merge"] == 1, turn.stems
