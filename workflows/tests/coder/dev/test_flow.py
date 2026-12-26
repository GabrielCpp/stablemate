from __future__ import annotations

import functools
import json
import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.blueprint import NODE_ATTR, node_spec
from workhorse.pyflow.engine import RunEnv
from workhorse_workflows.coder.dev import dev as dev_module
from workhorse_workflows.coder.role.turn_limit import CUT_CONTINUE_NOTE
from workhorse_workflows.coder.work_item import Outcome, story_folder
from workhorse_workflows.kit.git import head_sha

from _epics import epics_root
from coder.dev.conftest import BookCheckStandIn, CopyStandIn, ResolveStandIn
from coder.dev.fake_agent import BLOCK_NOTE, FakeAgent
from coder.dev.story import EPIC, STORY, make_dev, make_work

CASES = (
    f"{STORY}/case-1: a destination starting with // passes as internal Rule: a destination is a path. Source: criterion 2",
    f"{STORY}/case-2: an empty destination answers 500",
)


def test_a_fresh_item_takes_one_turn_and_leaves_its_repo_clean(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    git: Callable[..., subprocess.CompletedProcess],
) -> None:
    agent = FakeAgent(workspace)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result == Outcome(status="passed"), result
    assert agent.turns == ["build"], agent.turns
    assert git(workspace["api"], "status", "--porcelain").stdout == ""


def test_a_returning_item_hands_the_build_what_is_red(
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
    assert handed["report"] == "\n\n".join(CASES)


def test_a_repair_hears_only_what_is_red_now(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dev_module.Dev, "chain_session", lambda _self, key: key)
    agent = FakeAgent(workspace, misnamed=1)

    drive_flow(make_dev(docs, problems=CASES), env(), agent)

    assert agent.stems == ["dev-build", "dev-follow-up"]
    first, again = (str(args["report"]) for args in agent.args)
    assert CASES[0] in first and CASES[0] not in again
    assert "services/nowhere" in again


def test_a_plan_that_names_no_real_service_goes_back_to_the_build(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    agent = FakeAgent(workspace, misnamed=1)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["build", "build"], agent.turns
    assert "services/nowhere" in str(agent.args_for("build")[1]["report"])


def test_a_repair_that_names_no_service_keeps_the_recorded_plan(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    agent = FakeAgent(workspace, terse=True)
    drive_flow(make_dev(docs), env(), agent)

    result = drive_flow(make_dev(docs, problems=CASES), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["build", "build"], agent.turns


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

    assert seen == [["build"]], seen


def test_build_churn_parks_through_resolve(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    agent = FakeAgent(workspace, misnamed=3)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.counts()["build"] == 4, agent.turns
    assert resolve.modes == ["operator"], resolve.modes
    assert "build was entered 3 times" in resolve.asked[0].note, resolve.asked[0]
    assert agent.args_for("build")[3]["note"] == resolve.answer


def test_a_story_the_builder_marked_finished_goes_back_to_it(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The run picks work off that line, so a builder's stamp drops the story out of QA."""
    story = epics_root() / EPIC / "stories" / STORY / "story.md"
    written = story.read_text(encoding="utf-8")

    class _Stamping(FakeAgent):
        def _code(self, data: dict[str, Any]) -> None:
            super()._code(data)
            story.write_text(written if self.code_turns > 1 else written.replace("Not started", "QA passed"), encoding="utf-8")

    agent = _Stamping(workspace)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["build", "build"], agent.turns
    assert "Gate: story status" in str(agent.args_for("build")[1]["report"])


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
    assert agent.turns == ["build", "build"], agent.turns
    assert resolve.modes == ["auto"], resolve.modes
    assert BLOCK_NOTE in resolve.asked[0].note, resolve.asked[0]
    assert agent.args_for("build")[1]["note"] == resolve.answer


def test_a_refused_plan_after_an_answer_does_not_order_the_answer_again(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dev_module.Dev, "chain_session", lambda _self, key: key)
    agent = FakeAgent(workspace, blocked={"build": 1}, misnamed=2)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    _, answered, repair = agent.args_for("build")
    assert answered["note"] == resolve.answer
    assert "services/nowhere" in str(repair["report"])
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
    assert agent.turns == ["build", "build", "build"], agent.turns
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


def test_dev_runs_deterministic_gates_and_records_snapshot(
    docs: Path,
    workspace: dict[str, Path],
    copies: CopyStandIn,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    git: Callable[..., subprocess.CompletedProcess],
) -> None:
    copies.finds("api/links.go:1-9", str(workspace["api"]))
    agent = FakeAgent(workspace)
    run_env = env()

    result = drive_flow(make_dev(docs), run_env, agent)

    assert result.status == "passed", result
    assert agent.turns == ["build", "build"], agent.turns
    assert "api/links.go:1-9" in str(agent.args_for("build")[1]["report"])
    snapshot = story_folder.launch_run_folder(run_env.run_dir) / "gates" / f"{STORY}.json"
    assert snapshot.is_file()
    saved = json.loads(snapshot.read_text(encoding="utf-8"))
    assert saved == {"heads": {str(workspace["api"].resolve()): head_sha(workspace["api"])}}
    assert git(docs, "status", "--porcelain").stdout == ""


def test_dev_runs_book_check_and_loops_on_stale_book(
    docs: Path,
    workspace: dict[str, Path],
    book_checks: BookCheckStandIn,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    book_checks.fails("services.api: stale claims ListNotes")
    agent = FakeAgent(workspace)

    result = drive_flow(make_dev(docs), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["build", "build"], agent.turns
    report = str(agent.args_for("build")[1]["report"])
    assert "Check: ostler book check services.api" in report
    assert "stale claims ListNotes" in report
    assert [call["service"] for call in book_checks.calls] == ["api", "web", "api", "web"]


@pytest.mark.parametrize("prefix", dev_module.MECHANICAL_PREFIXES)
def test_is_mechanical_accepts_every_mechanical_prefix(prefix: str) -> None:
    assert dev_module._is_mechanical(make_work((f"{prefix}detail",)))


def test_is_mechanical_rejects_non_mechanical_and_mixed_work() -> None:
    assert not dev_module._is_mechanical(make_work(()))
    assert not dev_module._is_mechanical(make_work(("Gate: lint", CASES[0])))
    assert not dev_module._is_mechanical(make_work(("Check: ostler book run services.api",)))
    assert not dev_module._is_mechanical(make_work(("Check: the checker's tests",)))
    assert not dev_module._is_mechanical(make_work(("Check: the operator's answer",)))
    assert not dev_module._is_mechanical(make_work(("Gate: lint",)).told(CUT_CONTINUE_NOTE))
    assert not dev_module._is_mechanical(make_work(("Gate: lint",)).told("keep the fallback"))


def test_mechanical_follow_up_uses_fresh_medium_session_and_keeps_chain_for_review_follow_up(
    docs: Path,
    workspace: dict[str, Path],
    copies: CopyStandIn,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dev_module.Dev, "chain_session", lambda _self, key: key)
    copies.finds("api/links.go:1-9", str(workspace["api"]))
    run_env = env()
    agent = FakeAgent(workspace)

    first = drive_flow(make_dev(docs), run_env, agent)
    second = drive_flow(make_dev(docs, problems=CASES), run_env, agent)

    assert first.status == "passed" and second.status == "passed"
    assert agent.stems == ["dev-build", "dev-follow-up", "dev-follow-up"]
    build_node, mechanical_node, review_node = agent.nodes
    build_kw, mechanical_kw, review_kw = agent.call_kwargs
    assert build_node.power == "max" and build_kw["resume_session"] is True and build_kw["session_chain"]
    assert mechanical_node.power == "medium"
    assert mechanical_kw["resume_session"] is False and mechanical_kw["session_chain"] == ""
    assert mechanical_kw["rebrief"] is None
    assert agent.args[1]["fresh_session"] is True
    assert review_node.power == "high"
    assert review_kw["resume_session"] is True
    assert review_kw["session_chain"] == build_kw["session_chain"]
    assert review_kw["rebrief"] is not None
    assert agent.args[2]["fresh_session"] is False


