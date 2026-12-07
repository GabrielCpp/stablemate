"""A story runs in a worktree of its own branch and the operator's checkout is left as it was."""
from __future__ import annotations

import logging
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from workhorse.catalog import entry_for
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder import workflow as coder_workflow
from workhorse_workflows.coder.qa.flow import Qa
from workhorse_workflows.coder.shared import branches, delivery, story_commit, worktree
from workhorse_workflows.coder.shared.schemas.story import StoryPaths
from workhorse_workflows.kit.worktrees import ensure_branch, ensure_worktree

Git = Callable[..., subprocess.CompletedProcess]

STORY = "STORY-1"


def _state(git: Git, repo: Path) -> tuple[str, str, str]:
    return (
        git(repo, "rev-parse", "HEAD").stdout,
        git(repo, "branch", "--show-current").stdout,
        git(repo, "status", "--porcelain", "-uall").stdout,
    )


def test_a_story_run_leaves_the_operator_checkout_on_its_branch(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    (planned / "notes.txt").write_text("mine\n", encoding="utf-8")
    before = _state(git, planned)

    opened = branches.open_story(logger, STORY, repo_dir=str(planned))

    assert _state(git, planned) == before
    assert opened.story_branch == f"story/{STORY}"
    assert Path(opened.worktree) != planned
    assert git(Path(opened.worktree), "branch", "--show-current").stdout.strip() == opened.story_branch


def test_a_story_run_cuts_only_the_story_branch_from_trunk(planned: Path, logger: logging.Logger, git: Git) -> None:
    opened = branches.open_story(logger, STORY, repo_dir=str(planned))

    assert git(planned, "branch", "--list", "epic/*").stdout == ""
    assert git(planned, "rev-parse", opened.story_branch).stdout == git(planned, "rev-parse", "main").stdout
    assert git(planned, "branch", "--format=%(refname:short)", "--list", "story/*", "epic/*", "coder/*").stdout.split() == [
        f"story/{STORY}"
    ]


def test_every_cut_writes_the_record_of_its_branch(planned: Path, logger: logging.Logger, git: Git) -> None:
    artifacts = _init_artifacts_repo(git)
    run_dir = str(planned / "run")

    opened = branches.open_story(logger, STORY, repo_dir=str(planned), run_dir=run_dir)

    assert delivery.read_record(planned, opened.story_branch) == delivery.Record(
        parent="", fork=git(planned, "rev-parse", "main").stdout.strip(), run=run_dir
    )
    assert delivery.read_record(artifacts, opened.story_branch) is not None
    assert git(planned, "config", "--get", f"branch.{opened.story_branch}.coder-run").stdout.strip() == run_dir


def test_a_relaunch_keeps_the_record_of_the_branch_it_reuses(planned: Path, logger: logging.Logger, git: Git) -> None:
    first = branches.open_story(logger, STORY, repo_dir=str(planned), run_dir="one")
    (Path(first.worktree) / "more.py").write_text("x\n", encoding="utf-8")
    git(Path(first.worktree), "add", "-A")
    git(Path(first.worktree), "commit", "-qm", "more")

    branches.open_story(logger, STORY, repo_dir=str(planned), run_dir="two")

    record = delivery.read_record(planned, first.story_branch)
    assert record is not None
    assert (record.run, record.fork) == ("one", git(planned, "rev-parse", "main").stdout.strip())


def test_a_run_branch_named_by_the_flow_is_the_one_cut(planned: Path, logger: logging.Logger, git: Git) -> None:
    opened = branches.open_story(logger, STORY, repo_dir=str(planned), branch="coder/nightly")

    assert opened.story_branch == "coder/nightly"
    assert git(planned, "branch", "--list", "story/*").stdout == ""
    assert git(Path(opened.worktree), "branch", "--show-current").stdout.strip() == "coder/nightly"


def test_a_checkout_holding_the_story_branch_parks_the_run_on_a_question(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    git(planned, "branch", f"story/{STORY}")
    git(planned, "checkout", "-q", f"story/{STORY}")

    opened = branches.open_story(logger, STORY, repo_dir=str(planned))

    assert opened.held == str(planned)
    assert opened.worktree == ""
    assert str(planned) in branches.held_question([opened.held], opened.story_branch)


def test_a_story_stacks_on_a_requested_base_branch(planned: Path, logger: logging.Logger, git: Git) -> None:
    git(planned, "checkout", "-q", "-b", "feat/parent")
    (planned / "parent.py").write_text("x\n", encoding="utf-8")
    git(planned, "add", "-A")
    git(planned, "commit", "-qm", "add parent.py")
    parent = git(planned, "rev-parse", "HEAD").stdout
    git(planned, "checkout", "-q", "main")

    opened = branches.open_story(logger, STORY, repo_dir=str(planned), base_branch="feat/parent")

    assert git(planned, "rev-parse", opened.story_branch).stdout == parent
    assert (Path(opened.worktree) / "parent.py").is_file()
    assert git(planned, "branch", "--show-current").stdout.strip() == "main"


def test_a_story_refuses_an_unknown_base_branch(planned: Path, logger: logging.Logger) -> None:
    with pytest.raises(WorkflowFailed, match="feat/missing"):
        branches.open_story(logger, STORY, repo_dir=str(planned), base_branch="feat/missing")



def _farrier_that_writes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bin_dir = tmp_path / "farrier-bin"
    bin_dir.mkdir()
    stub = bin_dir / "farrier"
    stub.write_text('#!/bin/sh\nprintf "generated\\n" > "${3:-.}/Makefile"\n', encoding="utf-8")
    stub.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")


def test_a_fresh_worktree_whose_hook_generates_files_does_not_park_the_story(
    planned: Path,
    logger: logging.Logger,
    git: Git,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (planned / "agents.yml").write_text("library: x\n", encoding="utf-8")
    git(planned, "add", "agents.yml")
    git(planned, "commit", "-qm", "add agents.yml")
    _farrier_that_writes(tmp_path, monkeypatch)

    opened = branches.open_story(logger, STORY, repo_dir=str(planned))
    tree = Path(opened.worktree)
    snapshot = worktree.snapshot_worktree_state(logger, roots=[str(tree)])
    (tree / "Makefile").write_text("generated\n", encoding="utf-8")
    verdict = story_commit.check_repos_clean(
        logger, preexisting=snapshot.entries, repo_dir=str(tree), roots=[str(tree)]
    )

    assert verdict.dirty == []


def test_the_books_branch_is_cut_from_the_artifacts_trunk_and_no_epic_branch_exists(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    artifacts = Path(os.environ["STABLEMATE_ARTIFACTS_DIR"])
    git(artifacts, "init", "-q", "-b", "main")
    git(artifacts, "add", "-A")
    git(artifacts, "commit", "-qm", "the planned epic")
    base = git(artifacts, "rev-parse", "HEAD").stdout

    opened = branches.open_story(logger, STORY, repo_dir=str(planned))

    assert git(artifacts, "rev-parse", opened.story_branch).stdout == base
    assert git(artifacts, "branch", "--list", "epic/*").stdout == ""


def test_the_books_branch_starts_at_the_parents_book_branch(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    artifacts = Path(os.environ["STABLEMATE_ARTIFACTS_DIR"])
    git(artifacts, "init", "-q", "-b", "main")
    git(artifacts, "add", "-A")
    git(artifacts, "commit", "-qm", "the planned epic")
    git(artifacts, "checkout", "-q", "-b", "feat/parent")
    git(artifacts, "commit", "-q", "--allow-empty", "-m", "an earlier story")
    git(artifacts, "checkout", "-q", "main")
    git(planned, "branch", "feat/parent")
    parent = git(artifacts, "rev-parse", "feat/parent").stdout

    opened = branches.open_story(logger, STORY, repo_dir=str(planned), base_branch="feat/parent")

    assert git(artifacts, "rev-parse", opened.story_branch).stdout == parent
    record = delivery.read_record(artifacts, opened.story_branch)
    assert record is not None
    assert record.parent == "feat/parent"


def test_the_books_branch_is_never_cut_from_a_checked_out_feature_branch(
    planned: Path, logger: logging.Logger, git: Git
) -> None:
    artifacts = Path(os.environ["STABLEMATE_ARTIFACTS_DIR"])
    git(artifacts, "init", "-q", "-b", "main")
    git(artifacts, "add", "-A")
    git(artifacts, "commit", "-qm", "the planned epic")
    trunk = git(artifacts, "rev-parse", "main").stdout
    git(artifacts, "checkout", "-q", "-b", "wip")
    git(artifacts, "commit", "-q", "--allow-empty", "-m", "unrelated work")

    opened = branches.open_story(logger, STORY, repo_dir=str(planned))

    assert git(artifacts, "rev-parse", opened.story_branch).stdout == trunk


def _init_artifacts_repo(git: Git) -> Path:
    artifacts = Path(os.environ["STABLEMATE_ARTIFACTS_DIR"])
    git(artifacts, "init", "-q", "-b", "main")
    git(artifacts, "add", "-A")
    git(artifacts, "commit", "-qm", "the planned epic")
    return artifacts


def test_open_story_from_artifacts_dir_returns_linked_book_worktree_and_reuses_it(
    planned: Path,
    logger: logging.Logger,
    git: Git,
    name_workspace: Callable[[dict[str, Path]], None],
) -> None:
    artifacts = _init_artifacts_repo(git)
    (artifacts / "notes.txt").write_text("mine\n", encoding="utf-8")
    name_workspace({"acme": planned})
    head_before, branch_before, _ = _state(git, artifacts)

    first = branches.open_story(logger, STORY, repo_dir=str(artifacts), workspace="acme")
    second = branches.open_story(logger, STORY, repo_dir=str(artifacts), workspace="acme")

    head_after, branch_after, _ = _state(git, artifacts)
    assert (head_after, branch_after) == (head_before, branch_before)
    assert (artifacts / "notes.txt").read_text(encoding="utf-8") == "mine\n"
    assert first.worktree != ""
    assert Path(first.worktree) != artifacts
    assert git(Path(first.worktree), "branch", "--show-current").stdout.strip() == f"story/{STORY}"
    assert git(artifacts, "rev-parse", first.story_branch).stdout == git(artifacts, "rev-parse", "main").stdout
    assert second.worktree == first.worktree


def test_open_story_from_artifacts_dir_reports_held_when_artifacts_checkout_holds_story(
    planned: Path,
    logger: logging.Logger,
    git: Git,
) -> None:
    artifacts = _init_artifacts_repo(git)
    git(artifacts, "checkout", "-q", "-b", f"story/{STORY}")

    opened = branches.open_story(logger, STORY, repo_dir=str(artifacts))

    assert opened.held == str(artifacts)
    assert opened.worktree == ""


def test_open_story_from_artifacts_dir_refuses_unknown_base_branch(
    planned: Path,
    logger: logging.Logger,
    git: Git,
    name_workspace: Callable[[dict[str, Path]], None],
) -> None:
    artifacts = _init_artifacts_repo(git)
    name_workspace({"acme": planned})

    with pytest.raises(WorkflowFailed, match="feat/missing"):
        branches.open_story(
            logger, STORY, repo_dir=str(artifacts), workspace="acme", base_branch="feat/missing"
        )


def test_resolve_story_worktree_from_artifacts_dir_binds_active_story_worktree(
    planned: Path,
    logger: logging.Logger,
    git: Git,
    name_workspace: Callable[[dict[str, Path]], None],
) -> None:
    artifacts = _init_artifacts_repo(git)
    name_workspace({"acme": planned})
    opened = branches.open_story(logger, STORY, repo_dir=str(artifacts), workspace="acme")
    ensure_branch(planned, f"story/{STORY}", "HEAD")
    ensure_worktree(planned, f"story/{STORY}")

    bound = branches.resolve_story_worktree(
        logger, story_id=STORY, repo_dir=str(artifacts), workspace="acme"
    )

    assert bound.worktree == opened.worktree
    assert bound.branch == f"story/{STORY}"


def test_resolve_story_worktree_from_artifacts_dir_falls_back_to_member_story_worktree(
    planned: Path,
    logger: logging.Logger,
    git: Git,
    name_workspace: Callable[[dict[str, Path]], None],
) -> None:
    artifacts = _init_artifacts_repo(git)
    name_workspace({"acme": planned})
    ensure_branch(planned, f"story/{STORY}", "HEAD")
    member_tree = ensure_worktree(planned, f"story/{STORY}")

    bound = branches.resolve_story_worktree(
        logger, story_id=STORY, repo_dir=str(artifacts), workspace="acme"
    )

    assert Path(bound.worktree) == member_tree
    assert bound.branch == f"story/{STORY}"


def test_resolve_story_worktree_stays_in_custom_branch_linked_worktree(
    planned: Path,
    logger: logging.Logger,
    git: Git,
    name_workspace: Callable[[dict[str, Path]], None],
) -> None:
    _init_artifacts_repo(git)
    name_workspace({"acme": planned})
    ensure_branch(planned, f"story/{STORY}", "HEAD")
    ensure_worktree(planned, f"story/{STORY}")
    ensure_branch(planned, "feat/custom", "HEAD")
    custom_tree = ensure_worktree(planned, "feat/custom")

    bound = branches.resolve_story_worktree(
        logger, story_id=STORY, repo_dir=str(custom_tree), workspace="acme"
    )

    assert bound.worktree == ""
    assert bound.branch == "feat/custom"


def test_resolve_story_worktree_uses_current_checkouts_when_no_story_worktree_exists(
    planned: Path,
    logger: logging.Logger,
    git: Git,
    name_workspace: Callable[[dict[str, Path]], None],
) -> None:
    artifacts = _init_artifacts_repo(git)
    name_workspace({"acme": planned})

    bound = branches.resolve_story_worktree(
        logger, story_id=STORY, repo_dir=str(artifacts), workspace="acme"
    )

    assert bound.worktree == ""
    assert bound.branch == "main"


def test_qa_owner_active_repo_dir_reads_bound_worktree_from_ctx_across_resume(
    planned: Path,
) -> None:
    flow = Qa(story=STORY, repo_dir=str(planned))
    assert flow.active_repo_dir() == str(planned)

    flow._seal(StoryPaths(story_id=STORY, worktree="/tmp/story-worktree"))
    assert flow.active_repo_dir() == "/tmp/story-worktree"

    flow_unbound = Qa(story=STORY, repo_dir=str(planned))
    flow_unbound._seal(StoryPaths(story_id=STORY, worktree=""))
    assert flow_unbound.active_repo_dir() == str(planned)


def test_coder_catalog_omits_worktree_and_every_registered_flow_opts_out() -> None:
    entry = entry_for(coder_workflow.workflow, "workhorse-coder")

    assert "worktree" not in entry.params
    for name, flow_cls in coder_workflow.workflow.flows.items():
        assert flow_cls.ENGINE_WORKTREE is False, name
