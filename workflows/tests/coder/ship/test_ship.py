from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from _ship import ANSWER, BRANCH, NOTE, PR_URL, Hub, Owner, api_repo, operator
from workhorse.pyflow import park as pyflow_park
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.coder.ship.ship import Ship


def _ship(drive_flow: Callable[..., Any], env: Callable[..., RunEnv], owner: Owner, base: str = "") -> Any:
    flow = Ship(branch=BRANCH, base_branch=base, operator_mode="operator")
    with patch.object(pyflow_park, "wait_for_answer", operator()):
        return drive_flow(flow, env(), owner)


def test_a_run_that_changed_no_repo_opens_nothing_and_takes_no_turn(
    monkeypatch: pytest.MonkeyPatch, repo: Path, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    hub = Hub(monkeypatch, [])
    owner = Owner()

    shipped = _ship(drive_flow, env, owner)

    assert shipped.pr_urls == []
    assert not shipped.green
    assert hub.events == [("open", "")]
    assert owner.turns == []


def test_green_ci_costs_no_turn(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo: Path,
    named_repo: Callable[[str, Path], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    api = api_repo(named_repo, tmp_path)
    hub = Hub(monkeypatch, [api])
    owner = Owner()

    shipped = _ship(drive_flow, env, owner, base="story/P")

    assert shipped.green
    assert shipped.pr_urls == [PR_URL.format(name="api")]
    assert hub.events == [("open", "story/P"), ("poll", "api")]
    assert owner.turns == []


def test_red_ci_gets_one_turn_then_a_push_then_a_second_poll(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo: Path,
    named_repo: Callable[[str, Path], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    api = api_repo(named_repo, tmp_path)
    hub = Hub(monkeypatch, [api], {"api": ["failed", "passed"]})
    owner = Owner()

    shipped = _ship(drive_flow, env, owner)

    assert shipped.green
    assert hub.events == [("open", ""), ("poll", "api"), ("push", "api"), ("poll", "api")]
    assert len(owner.turns) == 1
    assert owner.turns[0]["report"] == "api is failed"
    assert owner.turns[0]["ci_branch"] == BRANCH


def test_the_fourth_entry_to_fix_asks_through_resolve_and_starts_a_fresh_count(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo: Path,
    named_repo: Callable[[str, Path], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    api = api_repo(named_repo, tmp_path)
    Hub(monkeypatch, [api], {"api": ["failed", "failed", "failed", "failed", "passed"]})
    owner = Owner()
    human = operator()
    flow = Ship(branch=BRANCH, operator_mode="operator")

    with patch.object(pyflow_park, "wait_for_answer", human):
        shipped = drive_flow(flow, env(), owner)

    assert shipped.green
    assert len(human.gates) == 1
    assert f"fix was entered 3 times for {api} and still came back" in human.gates[0]
    assert len(owner.turns) == 4
    assert ANSWER in owner.turns[3]["operator_context"]
    assert owner.turns[2]["operator_context"] == ""


def test_ci_the_token_cannot_read_asks_through_resolve_and_polls_again(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo: Path,
    named_repo: Callable[[str, Path], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    api = api_repo(named_repo, tmp_path)
    hub = Hub(monkeypatch, [api], {"api": ["blocked", "passed"]})
    owner = Owner()
    human = operator()

    with patch.object(pyflow_park, "wait_for_answer", human):
        shipped = drive_flow(Ship(branch=BRANCH, operator_mode="operator"), env(), owner)

    assert shipped.green
    assert "the CI token cannot read checks on api" in human.gates[0]
    assert hub.events == [("open", ""), ("poll", "api"), ("poll", "api")]
    assert owner.turns == []


def test_a_blocked_turn_asks_through_resolve_and_runs_again_with_the_answer(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo: Path,
    named_repo: Callable[[str, Path], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    api = api_repo(named_repo, tmp_path)
    hub = Hub(monkeypatch, [api], {"api": ["failed", "passed"]})
    owner = Owner("blocked", "fixed")
    human = operator()

    with patch.object(pyflow_park, "wait_for_answer", human):
        shipped = drive_flow(Ship(branch=BRANCH, operator_mode="operator"), env(), owner)

    assert shipped.green
    assert NOTE in human.gates[0]
    assert owner.turns[0]["operator_context"] == ""
    assert ANSWER in owner.turns[1]["operator_context"]
    assert hub.events.count(("push", "api")) == 1


def test_a_refused_push_asks_through_resolve_and_runs_again(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo: Path,
    named_repo: Callable[[str, Path], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    api = api_repo(named_repo, tmp_path)
    Hub(monkeypatch, [api], {"api": ["failed", "passed"]}, pushes=["failed", "pushed"])
    owner = Owner()
    human = operator()

    with patch.object(pyflow_park, "wait_for_answer", human):
        shipped = drive_flow(Ship(branch=BRANCH, operator_mode="operator"), env(), owner)

    assert shipped.green
    assert "Could not push the fix" in human.gates[0]
    assert len(owner.turns) == 2


def test_a_failed_pr_open_asks_through_resolve_and_retries_start(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo: Path,
    named_repo: Callable[[str, Path], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    api = api_repo(named_repo, tmp_path)
    hub = Hub(
        monkeypatch,
        [api],
        open_failures=[["api: push of run/r1 failed: remote rejected"], []],
    )
    owner = Owner()
    human = operator()

    with patch.object(pyflow_park, "wait_for_answer", human):
        shipped = drive_flow(Ship(branch=BRANCH, operator_mode="operator"), env(), owner)

    assert shipped.green
    assert len(human.gates) == 1
    assert "Could not push or open pull request(s)" in human.gates[0]
    assert "remote rejected" in human.gates[0]
    assert hub.events == [("open", ""), ("open", ""), ("poll", "api")]
    assert owner.turns == []


def test_ci_with_no_reading_asks_once_and_never_ends_green(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo: Path,
    named_repo: Callable[[str, Path], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    api = api_repo(named_repo, tmp_path)
    hub = Hub(monkeypatch, [api], {"api": ["unavailable"]})
    human = operator()

    with patch.object(pyflow_park, "wait_for_answer", human):
        shipped = drive_flow(Ship(branch=BRANCH, operator_mode="operator"), env(), Owner())

    assert not shipped.green
    assert shipped.pr_urls == [PR_URL.format(name="api")]
    assert len(human.gates) == 1
    assert "CI gave no reading on api: api is unavailable" in human.gates[0]
    assert hub.events == [("open", ""), ("poll", "api"), ("poll", "api")]


def test_a_repo_with_no_branch_ci_ends_without_a_question_and_not_green(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo: Path,
    named_repo: Callable[[str, Path], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    repos = [named_repo("web", tmp_path / "ws"), api_repo(named_repo, tmp_path)]
    hub = Hub(monkeypatch, repos, {"web": ["none"], "api": ["passed"]})
    human = operator()

    with patch.object(pyflow_park, "wait_for_answer", human):
        shipped = drive_flow(Ship(branch=BRANCH, operator_mode="operator"), env(), Owner())

    assert not shipped.green
    assert human.gates == []
    assert hub.events == [("open", ""), ("poll", "web"), ("poll", "api")]


def test_ci_that_starts_after_the_answer_ends_green(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo: Path,
    named_repo: Callable[[str, Path], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    api = api_repo(named_repo, tmp_path)
    Hub(monkeypatch, [api], {"api": ["unavailable", "passed"]})

    assert _ship(drive_flow, env, Owner()).green


def test_a_red_repo_is_fixed_before_an_unread_one_is_asked_about(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo: Path,
    named_repo: Callable[[str, Path], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    repos = [named_repo("web", tmp_path / "ws"), api_repo(named_repo, tmp_path)]
    Hub(monkeypatch, repos, {"web": ["unavailable"], "api": ["failed", "passed"]})
    owner = Owner()
    human = operator()

    with patch.object(pyflow_park, "wait_for_answer", human):
        shipped = drive_flow(Ship(branch=BRANCH, operator_mode="operator"), env(), owner)

    assert not shipped.green
    assert len(owner.turns) == 1
    assert len(human.gates) == 1
