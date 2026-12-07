"""End-to-end tests for the `review` flow: a report from fresh readings, and nothing filed."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow.engine import RunEnv

from coder.review.scripted import (
    OBLIGATIONS,
    READ,
    SEQUENCES,
    VERIFY,
    ScriptedAgent,
    candidate,
    confirmed,
    cut,
    dropped,
    failure,
    read,
    report_json,
    unavailable,
    verified,
)
from workhorse_workflows.coder.review.flow import Review
from workhorse_workflows.coder.review.nodes import resolve_review_target
from workhorse_workflows.coder.review.reviewers import RANKING, UNCOUNTED

Drive = Callable[..., Any]
Env = Callable[..., RunEnv]
Write = Callable[[Path, str], Path]


def tree_state(root: Path) -> list[str]:
    """Every path under `root`, so a flow that files something shows."""
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if ".git" not in p.parts)


def status_of(repo: Path) -> str:
    return subprocess.run(
        ["git", "status", "--porcelain", "-uall"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout


def test_a_cli_outside_the_ranking_reads_with_the_brief_and_reports_one_finding(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """Two candidates, one confirmed and one dropped, and the run files nothing."""
    before = tree_state(workspace["api"].parent)
    agent = ScriptedAgent(
        {
            READ: [read(candidate(), candidate("api/main.go:9", "a stale comment"))],
            VERIFY: [verified(confirmed(1), dropped(2))],
        }
    )
    run_env = env()

    report = drive_as(Review(base="main"), run_env, agent, cli="codex")

    assert report.status == "findings", report
    assert [f.target for f in report.findings] == ["api/main.go:3"], report.findings
    assert [v.number for v in report.dropped] == [2], report.dropped
    assert report.reviewer == "stablemate-brief", report
    assert report.summary.startswith("Read by stablemate-brief on codex"), report.summary
    assert "1 confirmed, 1 dropped, 0 unverified" in report.summary, report.summary
    assert report.shortfalls == [], report.shortfalls
    run_dir = run_env.writer.run_dir
    assert (run_dir / "review.md").is_file()
    assert report_json(run_dir)["status"] == "findings"
    assert "api/main.go:3" in (run_dir / "review.md").read_text(encoding="utf-8")
    assert agent.counts() == {READ: 1, VERIFY: 1}, agent.counts()
    assert [r["path"] for r in agent.args_for(READ)[0]["repos"]] == [str(workspace["api"])]
    assert tree_state(workspace["api"].parent) == before
    assert status_of(workspace["api"]) == ""


def test_claude_with_the_skill_reads_it_with_the_depth_alone(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """The skill's name and its depth, with no target, reach the read."""
    agent = ScriptedAgent({READ: [read(candidate())], SEQUENCES: [read()], VERIFY: [verified(confirmed(1))]})

    report = drive_as(
        Review(base="main", reviewer="claude-code-review", depth="high"), env(), agent, cli="claude"
    )

    first = agent.args_for(READ)[0]
    assert (first["reviewer_kind"], first["skill"], first["arguments"]) == (
        "skill",
        "code-review",
        "high",
    ), first
    assert report.reviewer == "claude-code-review", report
    assert report.shortfalls == [], report.shortfalls


def test_claude_reads_with_the_official_review_plugin_and_no_arguments(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """The plugin's namespaced command reaches the read without `--comment`, so it posts nothing to the pull request."""
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [verified(confirmed(1))]})

    report = drive_as(Review(base="main", reviewer="claude-plugin-code-review"), env(), agent, cli="claude")

    first = agent.args_for(READ)[0]
    assert (first["reviewer_kind"], first["skill"], first["arguments"]) == ("skill", "code-review:code-review", ""), first
    assert report.reviewer == "claude-plugin-code-review", report


def test_copilot_reads_with_the_agent_its_cli_ships(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """The agent's name reaches the read, and the report names Copilot's own reviewer."""
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [verified(confirmed(1))]})

    report = drive_as(Review(base="main"), env(), agent, cli="copilot")

    first = agent.args_for(READ)[0]
    assert (first["reviewer_kind"], first["agent"]) == ("agent", "code-review"), first
    assert report.reviewer == "copilot-code-review", report
    assert report.shortfalls == [], report.shortfalls


def test_a_copilot_without_the_agent_falls_to_the_brief_and_says_what_to_update(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """A session whose tool starts no such agent says so, and the brief reads the change."""
    agent = ScriptedAgent({READ: [unavailable(), read(candidate())], VERIFY: [verified(confirmed(1))]})

    report = drive_as(Review(base="main"), env(), agent, cli="copilot")

    assert report.reviewer == "stablemate-brief", report
    assert any("update the Copilot CLI" in notice for notice in report.shortfalls), report.shortfalls


@pytest.mark.parametrize(
    ("cli", "reviewer", "command"),
    [
        ("codex", "codex-review", "codex exec review --base <base>"),
        ("opencode", "opencode-review", "opencode run --command review <base>"),
    ],
)
def test_a_cli_whose_review_is_a_command_reads_with_it_when_asked_by_name(
    workspace: dict[str, Path], env: Env, drive_as: Drive, cli: str, reviewer: str, command: str
) -> None:
    """The command reaches the read, and the report names the CLI's own reviewer."""
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [verified(confirmed(1))]})

    report = drive_as(Review(base="main", reviewer=reviewer), env(), agent, cli=cli)

    first = agent.args_for(READ)[0]
    assert (first["reviewer_kind"], first["command"]) == ("command", command), first
    assert report.reviewer == reviewer, report


@pytest.mark.parametrize("cli", sorted(c for c in UNCOUNTED if c not in RANKING))
def test_a_reviewer_no_comparison_has_counted_stays_out_of_the_ranking(
    workspace: dict[str, Path], env: Env, drive_as: Drive, cli: str
) -> None:
    """A review nobody steered reads with the brief until the CLI's command has shown its count."""
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [verified(confirmed(1))]})

    report = drive_as(Review(base="main"), env(), agent, cli=cli)

    assert agent.args_for(READ)[0]["reviewer_kind"] == "brief", agent.args_for(READ)[0]
    assert report.reviewer == "stablemate-brief", report


def test_no_candidate_means_no_verify_turn_and_a_clean_report(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """Nothing to check, so the verify turn never runs."""
    agent = ScriptedAgent({READ: [read()]})

    report = drive_as(Review(base="main"), env(), agent)

    assert report.status == "clean", report
    assert agent.counts() == {READ: 1}, agent.counts()


def test_a_verify_that_fails_twice_lists_the_candidates_and_confirms_nothing(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """A reader's claims are never promoted to findings without a check."""
    agent = ScriptedAgent({READ: [read(candidate())], VERIFY: [failure(), failure()]})

    report = drive_as(Review(base="main"), env(), agent)

    assert report.status == "unverified", report
    assert report.confirmed == [] and report.findings == []
    assert [c.target for c in report.unverified] == ["api/main.go:3"], report.unverified
    assert agent.counts() == {READ: 1, VERIFY: 2}, agent.counts()
    assert report.shortfalls, report


def test_a_brief_that_fails_twice_with_no_rank_left_fails_the_run_and_the_report_says_unread(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """A review that read nothing never reads as clean."""
    agent = ScriptedAgent({READ: [failure(), cut()]})
    run_env = env()

    with pytest.raises(WorkflowFailed):
        drive_as(Review(base="main"), run_env, agent)

    run_dir = run_env.writer.run_dir
    assert report_json(run_dir)["status"] == "unread"
    assert "Unread" in (run_dir / "review.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("repo", "name", "content"),
    [
        pytest.param("api", "main.go", "package other\n", id="a-file-of-the-repo-under-review"),
        pytest.param("web", "stray.txt", "a reader wrote this\n", id="a-repo-with-nothing-to-review"),
    ],
)
def test_a_read_that_changes_a_checkout_is_unread_and_names_the_repo(
    repo: str, name: str, content: str, workspace: dict[str, Path], env: Env, drive_as: Drive, write: Write
) -> None:
    """A reader that edits a file voids the reading, in the repo it reviews or in one still in its reach."""

    def edit(stem: str) -> None:
        if stem == READ:
            write(workspace[repo] / name, content)

    agent = ScriptedAgent({READ: [read()]}, on_turn=edit)
    run_env = env()

    with pytest.raises(WorkflowFailed):
        drive_as(Review(base="main"), run_env, agent)

    saved = report_json(run_env.writer.run_dir)
    assert saved["status"] == "unread", saved
    assert str(workspace[repo]) in " ".join(saved["shortfalls"]), saved["shortfalls"]


def test_a_story_on_a_skill_reviewer_adds_the_obligations_turn(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive
) -> None:
    """The skill does not read the story, so another turn does."""
    agent = ScriptedAgent(
        {
            READ: [read(candidate())],
            OBLIGATIONS: [read(candidate("api/main.go:5", "the story's retry is missing"))],
            VERIFY: [verified(confirmed(1), confirmed(2, "api/main.go:5"))],
        }
    )

    report = drive_as(
        Review(base="main", story=story, reviewer="claude-code-review"),
        env(),
        agent,
        cli="claude",
    )

    assert agent.counts() == {READ: 1, OBLIGATIONS: 1, VERIFY: 1}, agent.counts()
    assert {c["source"] for c in agent.args_for(VERIFY)[0]["candidates"]} == {
        "claude-code-review",
        "stablemate-obligations",
    }
    assert report.status == "findings", report


def test_a_story_on_the_brief_reads_it_in_the_one_turn(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive
) -> None:
    """The brief carries the story itself, so no obligations turn runs."""
    agent = ScriptedAgent({READ: [read()]})

    drive_as(Review(base="main", story=story), env(), agent, cli="codex")

    assert agent.counts() == {READ: 1}, agent.counts()
    assert agent.args_for(READ)[0]["has_story"] is True


def test_a_read_that_fails_once_then_succeeds_records_no_shortfall(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """One retry is not a weaker review."""
    agent = ScriptedAgent({READ: [failure(), read()]})

    report = drive_as(Review(base="main"), env(), agent)

    assert report.status == "clean", report
    assert report.shortfalls == [], report.shortfalls
    assert agent.counts() == {READ: 2}, agent.counts()


def test_nothing_past_the_base_and_a_clean_tree_is_nothing_to_review(
    workspace: dict[str, Path], env: Env, drive_as: Drive, git: Callable[..., Any]
) -> None:
    """No commits past base and no edits: no repo is read and no turn runs."""
    git(workspace["api"], "switch", "-q", "main")
    agent = ScriptedAgent({})

    report = drive_as(Review(base="main"), env(), agent)

    assert report.status == "nothing", report
    assert agent.calls == []
    assert report.summary == "Nothing to review against main."


def test_a_dirty_tree_is_reviewed(
    workspace: dict[str, Path], env: Env, drive_as: Drive, git: Callable[..., Any], write: Callable[[Path, str], Path]
) -> None:
    """Uncommitted edits count as a change."""
    git(workspace["api"], "switch", "-q", "main")
    write(workspace["api"] / "new.go", "package new\n")
    agent = ScriptedAgent({READ: [read()]})

    report = drive_as(Review(base="main"), env(), agent)

    assert report.status == "clean", report
    assert [r.dirty for r in report.reviewed] == [True], report.reviewed


def test_an_unknown_base_raises(workspace: dict[str, Path], env: Env, drive_as: Drive) -> None:
    """A base no repo holds is a mistake, not an empty review."""
    with pytest.raises(WorkflowFailed, match="no-such-ref"):
        drive_as(Review(base="no-such-ref"), env(), ScriptedAgent({}))


def test_the_target_node_keeps_the_repos_that_hold_a_change(workspace: dict[str, Path]) -> None:
    """Resolution on real git: `api` is ahead, `web` is not."""
    target = resolve_review_target(logging.getLogger("test.review"), "main", workspace="acme")

    assert [Path(r.path).name for r in target.repos] == ["api"], target
