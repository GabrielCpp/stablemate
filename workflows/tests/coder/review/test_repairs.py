"""The repairs to the review flow after its first reading: one test for each defect it named."""
from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow.driver import Resume
from workhorse.pyflow.engine import RunEnv
from workhorse.templates import render

from coder.review.scripted import (
    READ,
    VERIFY,
    ScriptedAgent,
    candidate,
    confirmed,
    dropped,
    read,
    report_json,
    verified,
)
from workhorse_workflows.coder.review import flow as review_flow
from workhorse_workflows.coder.review.flow import Review
from workhorse_workflows.coder.review.nodes import checkout_state, resolve_review_target
from workhorse_workflows.coder.shared.schemas.review import Verdict

Drive = Callable[..., Any]
Env = Callable[..., RunEnv]
Git = Callable[..., Any]
Write = Callable[[Path, str], Path]

CODER = Path(review_flow.__file__).resolve().parent.parent
REPOS = [{"path": "/ws/api", "base": "main", "head": "a" * 40, "dirty": False}]
LOG = logging.getLogger("test.review")


def prompt(name: str, **args: Any) -> str:
    return render(f"review/prompts/{name}.md", {"repos": REPOS, "has_story": False, **args}, CODER)


def test_the_skill_prompt_names_the_range_as_the_scope_and_the_skill_gets_only_the_depth() -> None:
    """A base passed as the skill's target would make it review the base instead of the change."""
    text = prompt(
        "review-read", reviewer_kind="skill", skill="code-review", arguments="high", result_schema="{}"
    )

    assert "with the arguments `high`" in text, text
    assert 'range listed under "The change under review"' in text, text
    assert "that range wins" in text, text
    assert "in place of the base" not in text, text


def test_the_agent_prompt_names_the_agent_and_forbids_a_reading_by_the_session_itself() -> None:
    """A session that reviews in the agent's place would be reported as the agent's reading."""
    text = prompt("review-read", reviewer_kind="agent", agent="code-review", result_schema="{}")

    assert "agent type named `code-review`" in text, text
    assert "do not review the change yourself" in text, text
    assert "that range wins" in text, text


def test_the_command_prompt_names_the_command_and_tells_a_missing_one_from_a_failed_one() -> None:
    """A command that crashed is a failed turn, and only a missing one lets the review fall a rank."""
    text = prompt("review-read", reviewer_kind="command", command="codex exec review --base <base>", result_schema="{}")

    assert "`codex exec review --base <base>`" in text, text
    assert "does not exist, reply with status `unavailable`" in text, text
    assert "do not review the change yourself" in text, text
    assert "Any other failure of the command is a failure of this turn" in text, text


def test_the_obligations_reader_is_handed_the_story_and_never_the_plan() -> None:
    """A reader who holds the plan judges the code against the plan's reading of the story."""
    text = prompt("review-obligations", has_story=True, story_path="specs/s/story.md", spec_dir="specs/s", result_schema="{}")

    assert "specs/s/story.md" in text, text
    assert "plan.md" not in text, text
    assert "Acceptance Walk" not in text, text
    assert "Spec dir" not in text, text
    assert "Do not open the plan" in text, text


def test_the_brief_walks_the_sequences_itself_only_when_no_turn_of_their_own_runs() -> None:
    """The walks are read once: in their own turn at high depth, or inside the brief below it."""
    alone = prompt("review-read", sequences_turn=True, result_schema="{}")
    inline = prompt("review-read", sequences_turn=False, result_schema="{}")
    turn = prompt("review-sequences", result_schema="{}")

    assert "Sequences to walk" not in alone, alone
    assert "Sequences to walk" in inline, inline
    assert "Sequences to walk" in turn, turn
    assert "Lenses" not in turn, turn


def test_the_target_names_the_commands_that_show_staged_and_untracked_changes() -> None:
    """Plain `git diff` shows neither, so a change made of them read as empty."""
    text = prompt("_review-target")

    for command in ("git diff <base>...HEAD", "git diff HEAD", "git status --porcelain -uall"):
        assert f"`{command}`" in text, text
    assert "each untracked file" in text, text


def digest(path: Path) -> str:
    return checkout_state(LOG, [str(path)]).states[str(path)]


def test_the_digest_moves_when_a_modified_file_is_edited_again(
    workspace: dict[str, Path], write: Write
) -> None:
    """The porcelain line of a ` M` file reads the same after a second edit."""
    api = workspace["api"]
    write(api / "main.go", "package one\n")
    first = digest(api)
    write(api / "main.go", "package two\n")

    assert digest(api) != first


def test_the_digest_moves_when_an_untracked_file_is_rewritten(
    workspace: dict[str, Path], write: Write
) -> None:
    """The porcelain line of a `??` file reads the same after a rewrite."""
    api = workspace["api"]
    write(api / "new.go", "package one\n")
    first = digest(api)
    write(api / "new.go", "package two\n")

    assert digest(api) != first


def test_the_digest_moves_when_a_staged_file_is_reverted_in_the_tree(
    workspace: dict[str, Path], write: Write, git: Git
) -> None:
    """A staged edit that the tree then undoes still changes `git diff HEAD`."""
    api = workspace["api"]
    write(api / "main.go", "package one\n")
    git(api, "add", "main.go")
    first = digest(api)
    write(api / "main.go", "package main\n")

    assert digest(api) != first


def test_the_digest_moves_on_a_switch_to_another_branch_at_the_same_sha(
    workspace: dict[str, Path], git: Git
) -> None:
    """Two branches on one commit share a head sha and a status."""
    api = workspace["api"]
    git(api, "branch", "twin")
    first = digest(api)
    git(api, "switch", "-q", "twin")

    assert digest(api) != first


def test_the_digest_holds_when_nothing_changed(workspace: dict[str, Path], write: Write) -> None:
    """The comparison would otherwise call every run unread."""
    write(workspace["api"] / "new.go", "package one\n")

    assert digest(workspace["api"]) == digest(workspace["api"])


def test_a_merged_number_of_a_discarded_verdict_does_not_cover_its_candidate(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """A verdict for a candidate that does not exist is thrown away with everything it names."""
    agent = ScriptedAgent(
        {
            READ: [read(candidate(), candidate("api/main.go:9", "a leak"))],
            VERIFY: [verified(confirmed(1), {**dropped(9), "merged": [2]})],
        }
    )

    report = drive_as(Review(base="main"), env(), agent)

    assert [c.target for c in report.unverified] == ["api/main.go:9"], report
    assert [v.number for v in report.confirmed] == [1], report


def test_a_merged_number_that_points_at_its_own_verdict_or_out_of_range_covers_nothing(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """Only another candidate in range can be folded into a verdict."""
    agent = ScriptedAgent(
        {
            READ: [read(candidate(), candidate("api/main.go:9", "a leak"))],
            VERIFY: [verified({**confirmed(1), "merged": [1, 7]})],
        }
    )

    report = drive_as(Review(base="main"), env(), agent)

    assert [c.target for c in report.unverified] == ["api/main.go:9"], report


def test_an_empty_category_on_a_dropped_verdict_reads_as_none() -> None:
    """A verifier that follows the field's description sends an empty string."""
    verdict = Verdict.model_validate({**dropped(1), "category": ""})

    assert verdict.category is None


def test_a_confirmed_verdict_with_an_empty_category_is_still_refused() -> None:
    """An empty category is none, and a confirmed verdict needs one."""
    with pytest.raises(ValidationError, match="category"):
        Verdict.model_validate({**confirmed(1), "category": ""})


def test_a_repo_that_lacks_the_base_is_a_shortfall_and_the_others_are_read(
    workspace: dict[str, Path], env: Env, drive_as: Drive, git: Git
) -> None:
    """The report names the repo it left out."""
    git(workspace["web"], "branch", "-q", "-m", "trunk")
    agent = ScriptedAgent({READ: [read()]})

    report = drive_as(Review(base="main"), env(), agent)

    assert report.status == "clean", report
    [notice] = report.shortfalls
    assert "web" in notice and "main" in notice, notice
    assert "Weaker than ranked" in report.summary, report.summary


def test_a_nothing_report_carries_the_repos_it_left_out(
    workspace: dict[str, Path], env: Env, drive_as: Drive, git: Git
) -> None:
    """No change to read in the repos that hold the base, and one repo never checked."""
    git(workspace["api"], "switch", "-q", "main")
    git(workspace["web"], "branch", "-q", "-m", "trunk")

    report = drive_as(Review(base="main"), env(), ScriptedAgent({}))

    assert report.status == "nothing", report
    [notice] = report.shortfalls
    assert "web" in notice, notice
    assert notice in report.summary, report.summary


def test_a_repo_that_cannot_be_read_makes_the_run_unread(
    workspace: dict[str, Path], env: Env, drive_as: Drive, git: Git
) -> None:
    """A repo with no commit on its head holds a ref and still cannot be diffed."""
    git(workspace["web"], "switch", "-q", "--orphan", "bare")
    agent = ScriptedAgent({READ: [read()]})
    run_env = env()

    with pytest.raises(WorkflowFailed):
        drive_as(Review(base="main"), run_env, agent)

    saved = report_json(run_env.writer.run_dir)
    assert saved["status"] == "unread", saved
    assert "web" in " ".join(saved["shortfalls"]), saved["shortfalls"]


def test_a_declared_base_branch_is_the_start_of_the_range_when_no_base_is_given(
    workspace: dict[str, Path], write: Write, git: Git
) -> None:
    """A repo that declares `develop` does not answer for the commits `develop` already holds."""
    api = workspace["api"]
    write(api / "agents.yml", "repo:\n  base_branch: develop\n")
    git(api, "switch", "-q", "-c", "develop", "main")
    write(api / "dev.txt", "ahead of main\n")
    git(api, "add", "dev.txt")
    git(api, "commit", "-qm", "feat(api): develop work")
    develop = git(api, "rev-parse", "develop").stdout.strip()
    git(api, "switch", "-q", "topic")
    git(api, "rebase", "-q", "develop")

    target = resolve_review_target(LOG, "", workspace="acme")

    [repo] = target.repos
    assert repo.base == develop, repo


def test_a_declared_base_branch_the_repo_lacks_falls_back_to_the_trunk(
    workspace: dict[str, Path], write: Write, git: Git
) -> None:
    """The declaration names a branch this checkout does not hold."""
    api = workspace["api"]
    write(api / "agents.yml", "repo:\n  base_branch: develop\n")
    main = git(api, "rev-parse", "main").stdout.strip()

    target = resolve_review_target(LOG, "", workspace="acme")

    [repo] = target.repos
    assert repo.base == main, repo


def test_a_run_resumed_on_a_cli_that_lacks_its_reviewer_restarts_at_the_first_rank(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """The checkpoint holds a name the new roster does not offer."""
    run_env = env()
    drive_as(Review(base="main"), run_env, ScriptedAgent({READ: [read()]}), cli="codex")
    agent = ScriptedAgent({READ: [read()]})

    report = drive_as(
        Review(base="main"),
        env(run_dir=run_env.writer.run_dir),
        agent,
        cli="codex",
        resume=Resume(
            state="read", params={"reviewer": "claude-code-review"}, flow="Review",
            ctx={"dirs": []},
        ),
    )

    assert report.reviewer == "stablemate-brief", report
    assert report.shortfalls == ["claude-code-review is not offered on codex"], report.shortfalls
    assert agent.counts() == {READ: 1}, agent.counts()


def test_a_run_checkpointed_on_the_brief_resumes_on_it_after_a_switch_to_a_cli_with_one_reviewer(
    workspace: dict[str, Path], env: Env, drive_as: Drive
) -> None:
    """The brief is rank 2 on claude and rank 1 on codex, and the name finds it in both."""
    run_env = env()
    drive_as(Review(base="main"), run_env, ScriptedAgent({READ: [read()]}), cli="codex")

    report = drive_as(
        Review(base="main"),
        env(run_dir=run_env.writer.run_dir),
        ScriptedAgent({READ: [read()]}),
        cli="codex",
        resume=Resume(
            state="read", params={"reviewer": "stablemate-brief"}, flow="Review", ctx={"dirs": []}
        ),
    )

    assert report.reviewer == "stablemate-brief", report
    assert report.shortfalls == [], report.shortfalls


@pytest.mark.parametrize("depth", ["low", "medium", "high", "xhigh", "max"])
def test_each_depth_the_skill_knows_is_accepted(depth: str) -> None:
    assert Review.model_validate({"depth": depth}).depth == depth


@pytest.mark.parametrize("depth", ["hgih", "ultra", ""])
def test_a_depth_the_skill_does_not_know_is_refused(depth: str) -> None:
    with pytest.raises(ValidationError, match="depth"):
        Review.model_validate({"depth": depth})


