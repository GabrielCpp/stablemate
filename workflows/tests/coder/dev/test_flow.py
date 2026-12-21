from __future__ import annotations

import functools
import logging
import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from workhorse._vendor.stablemate_core import config as core_config
from workhorse.pyflow.blueprint import NODE_ATTR, node_spec
from workhorse.pyflow.engine import RunEnv

from _epics import epics_root
from coder.dev.conftest import ResolveStandIn
from coder.dev.fake_agent import BLOCK_NOTE, FakeAgent, git_head
from coder.dev.story import STORY, make_dev
from workhorse_workflows.coder.dev import dev as dev_module
from workhorse_workflows.coder.work_item import story_folder
from workhorse_workflows.coder.role.turn_limit import CUT_CONTINUE_NOTE
from workhorse_workflows.coder.review.nodes import record_review
from workhorse_workflows.coder.review.value import ReviewOutcome
from workhorse_workflows.coder.work_item import Item, Outcome

DEFECT = f"{STORY}/defect-1"
PROBLEM = f"{DEFECT}: a destination starting with // passes as internal"


def save_reviews() -> None:
    """Record three reviews of the story: each confirms one defect, and the last is the one handed over."""
    spec_dir = next(epics_root().rglob("review-answers.md")).parent
    found = {
        f"{STORY}/defect-0": "api/routes.go:3: an unknown path answers 200",
        DEFECT: "a destination starting with // passes as internal",
        f"{STORY}/defect-2": "a destination starting with a backslash passes as internal",
    }
    for fid, summary in found.items():
        report = ReviewOutcome(
            status="findings", defects=[Item(id=fid, kind="defect", status="pending", payload={"summary": summary})]
        )
        record_review(logging.getLogger(__name__), report, {}, str(spec_dir))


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


@pytest.mark.parametrize(
    ("target", "repeated"),
    [("api/links.go:9", True), ("links.go:9", True), ("api/other_links.go:9", False)],
)
def test_a_defect_where_an_earlier_answer_made_a_repair_reopens_the_design_first(
    target: str,
    repeated: bool,
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    drive_flow(make_dev(docs), env(), FakeAgent(workspace))
    drive_flow(make_dev(docs, problems=(PROBLEM,)), env(), FakeAgent(workspace))
    fixed = git_head(workspace["api"])
    save_reviews()
    agent = FakeAgent(workspace)
    problem = f"{STORY}/defect-2: {target}: a destination starting with a backslash passes as internal"

    drive_flow(make_dev(docs, problems=(problem,)), env(), agent)

    if repeated:
        assert agent.turns == ["redesign", "repair"], agent.turns
        redesign = agent.args_for("redesign")[0]
        told = str(redesign["repeats"])
        assert "api/links.go" in told
        assert DEFECT in told
        assert fixed in told
        assert str(redesign["earlier"]).splitlines() == [
            f"- `{STORY}/defect-0`: api/routes.go:3: an unknown path answers 200",
            f"- `{DEFECT}`: a destination starting with // passes as internal",
        ]
        assert f"{STORY}/defect-2" in str(redesign["findings"])
        assert f"{STORY}/defect-2" in str(agent.args_for("repair")[0]["findings"])
    else:
        assert agent.turns == ["repair"], agent.turns


def test_a_blocked_redesign_resumes_with_the_answer_and_still_holds_its_defects(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    resolve: ResolveStandIn,
) -> None:
    drive_flow(make_dev(docs), env(), FakeAgent(workspace))
    drive_flow(make_dev(docs, problems=(PROBLEM,)), env(), FakeAgent(workspace))
    agent = FakeAgent(workspace, blocked={"redesign": 1})
    problem = f"{STORY}/defect-2: api/links.go:9: a destination starting with a backslash passes as internal"

    result = drive_flow(make_dev(docs, problems=(problem,)), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["redesign", "redesign", "repair"], agent.turns
    resumed = agent.args_for("redesign")[1]
    assert resumed["note"] == resolve.answer
    assert f"{STORY}/defect-2" in str(resumed["findings"])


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
    drive_flow(make_dev(docs), env(), FakeAgent(workspace))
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
    from workhorse_workflows.coder.work_item.story_folder import SPEC_BOOK_PATHS_FILE
    from _epics import spec_dir

    spec = spec_dir(STORY)
    spec.mkdir(parents=True, exist_ok=True)
    (spec / SPEC_BOOK_PATHS_FILE).write_text('["services/app/journeys/x.py"]', encoding="utf-8")
    agent = FakeAgent(workspace)

    drive_flow(make_dev(docs), env(), agent)

    assert agent.args_for("implement")[0]["spec_book_paths"] == ["services/app/journeys/x.py"]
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


def test_a_handed_defect_left_unanswered_after_a_fix_lap_still_fails_lint(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    drive_flow(make_dev(docs), env(), FakeAgent(workspace))
    agent = FakeAgent(workspace, unanswered=True, withhold=1)

    result = drive_flow(make_dev(docs, problems=(PROBLEM,)), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["repair", "fix", "fix"], agent.turns
    assert "still open" in str(agent.args_for("fix")[1]["report"]), agent.args_for("fix")[1]["report"]


def test_evidence_in_the_book_worktree_is_seen_by_the_answer_check(
    tmp_path: Path,
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    git: Callable[..., subprocess.CompletedProcess],
    resolve: ResolveStandIn,
) -> None:
    drive_flow(make_dev(docs), env(), FakeAgent(workspace))
    top = core_config.ensure_artifacts_repo()
    git(top, "add", "-A")
    git(top, "commit", "-qm", "chore: the artifacts so far", "--allow-empty")
    book = tmp_path / "book"
    git(top, "worktree", "add", "-q", "-b", "story/STORY-1", str(book))
    (book / "journey.md").write_text("the book says it\n", encoding="utf-8")
    git(book, "add", "-A")
    git(book, "commit", "-qm", "docs: the book says it")
    git(docs, "checkout", "-q", "-b", "story/STORY-1")
    agent = FakeAgent(workspace, answer_from=book)

    result = drive_flow(make_dev(docs, problems=(PROBLEM,)), env(), agent)

    assert result.status == "passed", result
    assert agent.turns == ["repair"], agent.turns
