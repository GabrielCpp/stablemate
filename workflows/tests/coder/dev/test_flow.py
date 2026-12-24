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

from coder.dev import fake_agent
from coder.dev.conftest import ResolveStandIn
from coder.dev.fake_agent import BLOCK_NOTE, FakeAgent
from coder.dev.story import STORY, make_dev
from workhorse_workflows.coder.dev import dev as dev_module
from workhorse_workflows.coder.dev import story_check
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.role.turn_limit import CUT_CONTINUE_NOTE
from workhorse_workflows.coder.work_item import Outcome

CASES = (
    f"{STORY}/case-1: a destination starting with // passes as internal Rule: a destination is a path. Source: criterion 2",
    f"{STORY}/case-2: an empty destination answers 500",
)


def test_a_fresh_item_plans_builds_and_lints_clean(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    git: Callable[..., subprocess.CompletedProcess],
) -> None:
    agent = FakeAgent(workspace)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result == Outcome(status="passed"), result
    assert agent.turns == ["plan", "build"], agent.turns
    assert git(workspace["api"], "status", "--porcelain").stdout == ""


def test_found_cases_enter_the_build_and_no_plan(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    drive_flow(make_dev(docs), env(), FakeAgent(workspace))
    agent = FakeAgent(workspace)

    result = drive_flow(make_dev(docs, problems=CASES), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["build"], agent.turns
    handed = agent.args_for("build")[0]
    assert handed["cases"].splitlines() == [f"- {case}" for case in CASES]
    assert handed["report"] == ""


def test_a_red_gate_leaves_every_case_in_the_brief(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    drive_flow(make_dev(docs), env(), FakeAgent(workspace))
    agent = FakeAgent(workspace, red=1)

    drive_flow(make_dev(docs, problems=CASES), env(), agent)

    assert agent.turns == ["build", "build"], agent.turns
    again = agent.args_for("build")[1]
    brief = Path(str(again["brief_path"])).read_text(encoding="utf-8")
    assert all(case in brief for case in CASES), brief
    assert "undefined: allowList" in str(again["report"])


def test_every_red_check_goes_back_in_one_report(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A build that hears of its red test only after it repaired the lint spends a second lap on it."""
    both = "lint:\n\t@echo 'links.go:1: undefined: allowList'; exit 1\ntest:\n\t@echo 'links_test.go:9: want 400'; exit 1\n"
    monkeypatch.setattr(fake_agent, "RED_MAKEFILE", both)
    agent = FakeAgent(workspace, red=1)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["plan", "build", "build"], agent.turns
    report = str(agent.args_for("build")[1]["report"])
    assert "undefined: allowList" in report and "want 400" in report, report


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


def test_a_red_gate_goes_back_to_the_same_build(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    agent = FakeAgent(workspace, red=1)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["plan", "build", "build"], agent.turns
    report = str(agent.args_for("build")[1]["report"])
    assert report.startswith("Gate: "), report
    assert "undefined: allowList" in report, report


def test_a_copy_the_story_added_comes_back_to_the_build(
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
    report = str(agent.args_for("build")[1]["report"])
    assert "api/links.go:1-9" in report, report


def test_the_story_checks_judge_the_committed_build_and_send_it_back(
    git: Callable[..., subprocess.CompletedProcess],
    monkeypatch: pytest.MonkeyPatch,
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """A check reads committed work only, so a build left uncommitted would pass unread."""
    dirty: list[str] = []

    def failing(root: Path, since: str, pathspecs: tuple[str, ...] = ()) -> list[tuple[str, str]]:
        dirty.append(git(root, "status", "--porcelain").stdout)
        return [("make names", "links.go names a client")] if len(dirty) == 1 else []

    monkeypatch.setattr(story_check, "failing_checks", failing)
    agent = FakeAgent(workspace)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["plan", "build", "build"], agent.turns
    assert dirty == ["", ""]
    assert "links.go names a client" in str(agent.args_for("build")[1]["report"])


def test_build_churn_parks_through_resolve(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    agent = FakeAgent(workspace, red=4)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.counts()["build"] == 5, agent.turns
    assert resolve.modes == ["operator"], resolve.modes
    assert "build was entered 4 times" in resolve.asked[0].note, resolve.asked[0]
    assert agent.args_for("build")[4]["note"] == resolve.answer


def test_blocked_turn_reenters_same_state_with_answer(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    agent = FakeAgent(workspace, blocked={"build": 1})

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["plan", "build", "build"], agent.turns
    assert resolve.modes == ["auto"], resolve.modes
    assert BLOCK_NOTE in resolve.asked[0].note, resolve.asked[0]
    assert agent.args_for("build")[1]["note"] == resolve.answer


def test_a_red_gate_after_an_answer_does_not_order_the_answer_again(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dev_module.Dev, "chain_session", lambda _self, key: key)
    agent = FakeAgent(workspace, blocked={"build": 1}, red=1)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    _, answered, repair = agent.args_for("build")
    assert answered["note"] == resolve.answer
    assert "undefined: allowList" in str(repair["report"])
    assert repair["note"] == ""
    assert resolve.answer in Path(str(repair["brief_path"])).read_text(encoding="utf-8")


def test_first_cut_continues_and_second_cut_parks(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    agent = FakeAgent(workspace, cut=("build", "build"))

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["plan", "build", "build", "build"], agent.turns
    assert agent.args_for("build")[1]["note"] == CUT_CONTINUE_NOTE
    assert resolve.modes == ["operator"], resolve.modes


def test_a_first_cut_alone_never_asks(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    agent = FakeAgent(workspace, cut=("build",))

    drive_flow(make_dev(docs), env(), agent)

    assert resolve.asked == [], resolve.asked


def test_a_silence_cut_parks_on_the_first_cut(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    agent = FakeAgent(workspace, silent=("build",))

    drive_flow(make_dev(docs), env(), agent)

    assert resolve.modes == ["operator"], resolve.modes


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
    from workhorse_workflows.coder.work_item.story_folder import SPEC_BOOK_PATHS_FILE
    from _epics import spec_dir

    spec = spec_dir(STORY)
    spec.mkdir(parents=True, exist_ok=True)
    (spec / SPEC_BOOK_PATHS_FILE).write_text('["services/app/journeys/x.py"]', encoding="utf-8")
    agent = FakeAgent(workspace)

    drive_flow(make_dev(docs), env(), agent)

    assert agent.args_for("build")[0]["spec_book_paths"] == ["services/app/journeys/x.py"]
    assert story_folder.spec_book_paths(str(spec)) == ("services/app/journeys/x.py",)


def test_a_file_dirty_before_dev_starts_is_not_in_its_commit(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    git: Callable[..., subprocess.CompletedProcess],
) -> None:
    (workspace["api"] / "mine.txt").write_text("not the story's\n", encoding="utf-8")
    agent = FakeAgent(workspace, stray=True)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    committed = git(workspace["api"], "log", "--name-only", "--format=").stdout.split()
    assert "scratch.go" in committed, committed
    assert "mine.txt" not in committed, committed
    assert "?? mine.txt" in git(workspace["api"], "status", "--porcelain").stdout


