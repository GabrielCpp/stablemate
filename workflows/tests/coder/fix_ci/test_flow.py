"""End-to-end tests for the `fix_ci` flow: the walk, the owner's laps, and where each one parks."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from _fix_ci import (
    BRANCH,
    GREEN,
    OPERATOR_ANSWER,
    OWNER_NOTE,
    RED,
    GitHub,
    Turn,
    answers,
    walk,
)
from workhorse.artifacts import ArtifactWriter
from workhorse.pyflow import park as pyflow_park
from workhorse.pyflow.driver import read_resume
from workhorse.pyflow.engine import RunEnv
from workhorse.records import parse_checkpoint

from workhorse_workflows.coder.fix_ci.flow import FixCi
from workhorse_workflows.coder.shared.ci import push_ci_fix, select_ci_repo
from workhorse_workflows.coder.shared.owner import MAX_LAPS


def test_every_workspace_repo_is_checked_once_and_the_loop_ends(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
) -> None:
    """No token is not a red branch: every repo is polled, passed over, and not revisited."""
    run_env = env()
    turn = Turn()

    result = drive_flow(FixCi(branch=BRANCH), run_env, turn)

    assert walk(run_env) == ["api", "web"]
    assert result.status == "unavailable", result
    assert result.summary == (
        "no workspace repo left to check "
        "(no CI verdict for api: no GitHub token; web: no GitHub token)"
    ), "a repo that was never gated is named, not passed over in silence"
    assert turn.calls == [], "an unavailable verdict must never reach the owner"


def test_a_named_repo_pins_the_loop_to_that_one(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
) -> None:
    """`repo:` picks one repo and then finds it already processed, so the walk is length 1."""
    run_env = env()

    drive_flow(FixCi(repo="web", branch=BRANCH), run_env, Turn())

    assert walk(run_env) == ["web"]


def test_a_repo_absent_from_the_workspace_is_a_warning_not_a_failure(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    ran: Callable[..., bool],
) -> None:
    """A workspace that does not carry the named repo is a configuration difference."""
    run_env = env()

    result = drive_flow(FixCi(repo="mobile-app", branch=BRANCH), run_env, Turn())

    assert walk(run_env) == []
    assert ran(run_env, select_ci_repo) is True
    assert result.status == "unavailable", result
    assert result.summary == "no workspace repo left to check"


def test_no_branch_is_nothing_to_gate_on(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    ran: Callable[..., bool],
) -> None:
    """Without a branch the poll returns before it looks for a token, and the walk still runs."""
    run_env = env()

    result = drive_flow(FixCi(), run_env, Turn())

    assert walk(run_env) == ["api", "web"]
    assert ran(run_env, push_ci_fix) is False
    assert result.status == "unavailable", result


def test_a_red_branch_is_fixed_pushed_and_re_polled_until_it_is_green(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`poll → work → check`, once, and then the walk moves on."""
    github = GitHub(monkeypatch, runs=[RED, GREEN])
    run_env = env()
    turn = Turn()

    result = drive_flow(FixCi(repo="api", branch=BRANCH), run_env, turn)

    assert github.polls == 2, "the push must be followed by a fresh poll"
    assert github.pushes == [("api", BRANCH)]
    assert github.leases == [None], "a CI fix adds commits and never rewrites the branch"
    assert github.pr_refs == [BRANCH, BRANCH], "no pr_number given, both polls resolve by branch"
    assert result.status == "passed", result

    assert turn.counts() == {"fix-ci": 1}, turn.counts()
    rendered = turn.calls[0].pop("result_schema", None)
    assert rendered is not None and "fixed" in rendered, rendered
    assert turn.calls[0] == {
        "ci_branch": BRANCH,
        "report": "build#7(failure)",
        "operator_context": "",
    }, "the branch is the ref to check out"
    node = turn.nodes[0]
    assert node.power == "high"
    assert node.cwd == str(repos["api"])
    assert node.add_dirs == [
        str(repos["docs"]), str(repos["api"]), str(repos["web"])
    ], "the docs root is prepended to the workspace repos"


def test_checks_that_stay_red_past_the_lap_budget_park_instead_of_failing(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A spent budget is a block: the resolver escalates, and the answer resumes the owner."""
    github = GitHub(monkeypatch, runs=[RED] * (MAX_LAPS + 1) + [GREEN])
    run_env = env()
    turn = Turn()
    seen: list[tuple[Path, str]] = []

    with patch.object(pyflow_park, "wait_for_answer", answers(seen)):
        result = drive_flow(FixCi(repo="api", branch=BRANCH), run_env, turn)

    assert result.status == "passed", result
    assert turn.counts() == {"fix-ci": MAX_LAPS + 1, "resolve-operator": 1}, turn.counts()
    assert github.polls == MAX_LAPS + 2

    ((path, gate),) = seen
    assert path == repos["docs"] / ".agents/operator/ci-fix" / BRANCH.replace("/", "-") / "context.md", path
    assert (
        f"CI is still red for {BRANCH} in api after {MAX_LAPS} repair turn(s): build#7(failure)"
        in gate
    ), gate
    assert all(c["report"] == "build#7(failure)" for c in turn.calls[:MAX_LAPS]), turn.calls
    assert "CI is still red" in str(turn.calls[-1]["report"]), turn.calls[-1]
    assert OPERATOR_ANSWER in str(turn.calls[-1]["operator_context"]), turn.calls[-1]


def test_a_blocked_owner_in_human_mode_parks_and_resumes_with_the_answer(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A human operator is asked directly, and nothing is pushed before the answer."""
    github = GitHub(monkeypatch, runs=[RED, GREEN])
    run_env = env()
    turn = Turn("blocked", "fixed")
    seen: list[tuple[Path, str]] = []

    with patch.object(pyflow_park, "wait_for_answer", answers(seen)):
        result = drive_flow(FixCi(repo="api", branch=BRANCH, operator_mode="human"), run_env, turn)

    assert result.status == "passed", result
    assert turn.counts() == {"fix-ci": 2}, "human mode skips the resolver"
    assert github.pushes == [("api", BRANCH)], "only the answered turn's work is pushed"

    ((_, gate),) = seen
    assert OWNER_NOTE in gate, gate
    first, second = turn.calls
    assert first["operator_context"] == "", first
    assert OPERATOR_ANSWER in str(second["operator_context"]), second


def test_a_push_that_does_not_land_parks_instead_of_spending_a_lap(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A fix that cannot reach the remote can never turn CI green, so the run asks."""
    github = GitHub(monkeypatch, runs=[RED, GREEN], push_ok=False)
    run_env = env()
    turn = Turn()
    seen: list[tuple[Path, str]] = []
    fixed = answers(seen, then=lambda: setattr(github, "push_ok", True))

    with patch.object(pyflow_park, "wait_for_answer", fixed):
        result = drive_flow(FixCi(repo="api", branch=BRANCH), run_env, turn)

    assert result.status == "passed", result
    assert turn.counts() == {"fix-ci": 2, "resolve-operator": 1}, turn.counts()
    assert github.polls == 2, "the loop must not poll again after a push that did not land"
    ((_, gate),) = seen
    assert f"Could not push the fix for {BRANCH} in api" in gate, gate


def test_each_repo_gets_its_own_lap_budget(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The second repo does not inherit what the first spent, so it parks no sooner."""
    GitHub(monkeypatch, runs=[RED, GREEN, RED, RED, RED, GREEN])
    run_env = env()
    turn = Turn()

    result = drive_flow(FixCi(branch=BRANCH), run_env, turn)

    assert walk(run_env) == ["api", "web"]
    assert turn.counts() == {"fix-ci": 4}, "1 for api, 3 for web"
    assert result.status == "passed", result


def test_a_run_killed_in_the_owner_turn_resumes_on_that_turn_alone(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`work` holds nothing but the agent turn, so a resume re-runs the model call and no poll."""
    github = GitHub(monkeypatch, runs=[RED, GREEN])
    run_env = env()
    run_dir = run_env.writer.run_dir

    class _Killed(Turn):
        def __call__(self, node: Any, ctx: Any, *a: Any, **kw: Any) -> Any:
            super().__call__(node, ctx, *a, **kw)
            raise RuntimeError("killed in the owner turn")

    with pytest.raises(RuntimeError, match="killed in the owner turn"):
        drive_flow(FixCi(repo="api", branch=BRANCH), run_env, _Killed())

    assert github.polls == 1

    checkpoint = parse_checkpoint((run_dir / ArtifactWriter.CHECKPOINT_FILE).read_text())
    resume = read_resume(checkpoint)
    assert resume.state == "work", resume
    assert resume.flow == "FixCi", resume
    assert resume.params == {
        "loop": {
            "repo": "api",
            "repo_dir": str(repos["api"]),
            "processed": ["api"],
            "laps": 0,
            "unread": [],
            "merging": False,
            "merges": 0,
        },
        "report": "build#7(failure)",
        "blocks": 0,
    }, resume.params

    turn = Turn()
    result = drive_flow(FixCi(**resume.inputs), env(run_dir=run_dir), turn, resume)

    assert len(turn.calls) == 1, turn.calls
    assert github.polls == 2, "the resumed run re-enters on the owner turn, not on the poll"
    assert result.status == "passed", result


def test_a_ci_owner_turn_cut_at_its_deadline_parks_and_resumes_on_the_same_session(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    repos: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    GitHub(monkeypatch, runs=[RED, GREEN])
    turn = Turn(cut=("fix-ci",))
    seen: list[tuple[Path, str]] = []

    with patch.object(pyflow_park, "wait_for_answer", answers(seen)):
        result = drive_flow(FixCi(repo="api", branch=BRANCH), env(), turn)

    assert result.status == "passed", result
    ((_, gate),) = seen
    assert "ran out of its 3 h" in gate, gate
    assert "Its session is kept" in gate, gate
    assert turn.counts() == {"fix-ci": 2}, turn.counts()
    first, second = turn.every_kwargs
    assert first["session_chain"] == second["session_chain"] != ""
    assert second["resume_session"] is True
    assert OPERATOR_ANSWER in str(turn.calls[0]["operator_context"]), turn.calls
    assert turn.every_node[0].deadline == turn.every_node[0].timeout == 10800.0
