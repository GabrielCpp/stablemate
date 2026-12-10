from __future__ import annotations

import functools
import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.blueprint import NODE_ATTR, node_spec
from workhorse.pyflow.engine import RunEnv

from coder.dev.conftest import ResolveStandIn
from coder.dev.fake_agent import BLOCK_NOTE, FakeAgent
from coder.dev.story import STORY, make_dev
from workhorse_workflows.coder.dev import dev as dev_module
from workhorse_workflows.coder.shared import paths
from workhorse_workflows.coder.shared.owner import CUT_CONTINUE_NOTE
from workhorse_workflows.coder.work_item import Outcome

DEFECT = f"{STORY}/defect-1"
PROBLEM = f"{DEFECT}: a destination starting with // passes as internal"


def test_a_fresh_item_plans_implements_and_lints_clean(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    git: Callable[..., subprocess.CompletedProcess],
) -> None:
    agent = FakeAgent(workspace)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result == Outcome(status="passed"), result
    assert agent.turns == ["plan", "implement"], agent.turns
    assert git(workspace["api"], "status", "--porcelain").stdout == ""


def test_problems_handed_start_in_repair(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    drive_flow(make_dev(docs), env(), FakeAgent(workspace))
    agent = FakeAgent(workspace)

    result = drive_flow(make_dev(docs, problems=(PROBLEM,)), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["repair"], agent.turns
    assert DEFECT in str(agent.args_for("repair")[0]["findings"])


def test_plan_replan_returns_replan_outcome(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    agent = FakeAgent(workspace, replan=True)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result == Outcome(status="replan", notes="rescope the epic"), result
    assert agent.turns == ["plan"], agent.turns


def test_plan_record_committed(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent = FakeAgent(workspace)
    seen: list[list[str]] = []
    real = dev_module.commit_plan_record

    @functools.wraps(real)
    def spy(logger: Any, *args: Any, **kwargs: Any) -> Any:
        seen.append(list(agent.turns))
        return real(logger, *args, **kwargs)

    setattr(spy, NODE_ATTR, replace(node_spec(real), fn=spy))
    monkeypatch.setattr(dev_module, "commit_plan_record", spy)

    drive_flow(make_dev(docs), env(), agent)

    assert seen == [["plan"]], seen


def test_lint_failure_fixes_only_named_problems(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    agent = FakeAgent(workspace, red=1)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["plan", "implement", "fix"], agent.turns
    report = str(agent.args_for("fix")[0]["report"])
    assert report.startswith("Gate: "), report
    assert "undefined: allowList" in report, report


def test_a_copy_the_story_added_comes_back_as_a_fix(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    copies: Any,
) -> None:
    copies.finds("api/links.go:1-9", str(workspace["api"]))
    agent = FakeAgent(workspace)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    report = str(agent.args_for("fix")[0]["report"])
    assert "api/links.go:1-9" in report, report


def test_fix_churn_parks_through_resolve(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    agent = FakeAgent(workspace, red=4)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.counts()["fix"] == 4, agent.turns
    assert resolve.modes == ["operator"], resolve.modes
    assert "fix was entered 3 times" in resolve.asked[0].note, resolve.asked[0]
    assert agent.args_for("fix")[3]["note"] == resolve.answer


def test_blocked_turn_reenters_same_state_with_answer(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    agent = FakeAgent(workspace, blocked={"implement": 1})

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["plan", "implement", "implement"], agent.turns
    assert resolve.modes == ["auto"], resolve.modes
    assert BLOCK_NOTE in resolve.asked[0].note, resolve.asked[0]
    assert agent.args_for("implement")[1]["note"] == resolve.answer


def test_first_cut_continues_and_second_cut_parks(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    agent = FakeAgent(workspace, cut=("implement", "implement"))

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["plan", "implement", "implement", "implement"], agent.turns
    assert agent.args_for("implement")[1]["note"] == CUT_CONTINUE_NOTE
    assert resolve.modes == ["operator"], resolve.modes


def test_a_first_cut_alone_never_asks(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    agent = FakeAgent(workspace, cut=("implement",))

    drive_flow(make_dev(docs), env(), agent)

    assert resolve.asked == [], resolve.asked


def test_a_silence_cut_parks_on_the_first_cut(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    agent = FakeAgent(workspace, silent=("implement",))

    drive_flow(make_dev(docs), env(), agent)

    assert resolve.modes == ["operator"], resolve.modes


def test_unanswered_problem_fails_lint(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    agent = FakeAgent(workspace, unanswered=True)

    result = drive_flow(make_dev(docs, problems=(PROBLEM,)), env(), agent)

    assert result.status == "passed", result
    assert agent.turns[:2] == ["repair", "fix"], agent.turns
    report = str(agent.args_for("fix")[0]["report"])
    assert "still open" in report and DEFECT in report, report


def test_dev_returns_with_repos_clean(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    git: Callable[..., subprocess.CompletedProcess],
) -> None:
    agent = FakeAgent(workspace, stray=True)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert git(workspace["api"], "status", "--porcelain").stdout == ""
    assert git(docs, "status", "--porcelain").stdout == ""


def test_the_build_is_handed_the_book_paths_the_spec_recorded(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    from workhorse_workflows.coder.shared.paths import SPEC_BOOK_PATHS_FILE
    from _epics import spec_dir

    spec = spec_dir(STORY)
    spec.mkdir(parents=True, exist_ok=True)
    (spec / SPEC_BOOK_PATHS_FILE).write_text('["services/app/journeys/x.py"]', encoding="utf-8")
    agent = FakeAgent(workspace)

    drive_flow(make_dev(docs), env(), agent)

    assert agent.args_for("implement")[0]["spec_book_paths"] == ["services/app/journeys/x.py"]
    assert paths.spec_book_paths(str(spec)) == ("services/app/journeys/x.py",)
