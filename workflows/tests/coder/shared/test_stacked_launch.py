"""A launch stacked on a parent branch: its refusals, where each repository cuts from, and how a relaunch follows a parent that merged."""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

import pytest
from _stacked import CHILD, PARENT, SERVICES, Git, Hub, _beat, _commit, _launch, _open, _parent, _sha
from _workspace import Workspace
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder.shared import branches, delivery, stacking
from workhorse_workflows.kit.worktrees import has_branch, worktree_path


def test_a_base_branch_with_no_record_and_no_open_pr_is_refused_before_any_branch(stack: Workspace, hub: Hub) -> None:
    with pytest.raises(WorkflowFailed, match="no open pull request"):
        _launch(stack, base=PARENT)

    assert not has_branch(stack.api, CHILD)
    assert not has_branch(stack.artifacts, CHILD)


def test_a_base_branch_with_an_open_pr_in_one_repository_is_accepted(stack: Workspace, git: Git, hub: Hub) -> None:
    _parent(git, stack.web, hub)

    assert _launch(stack, base=PARENT).parent == PARENT


def test_a_branch_stacked_on_one_parent_refuses_another_and_keeps_its_own_when_omitted(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub
) -> None:
    _parent(git, stack.api, hub)
    _open(logger, stack, base=PARENT)

    with pytest.raises(WorkflowFailed, match=f"stacked on {PARENT}"):
        _launch(stack, base="story/Q")

    assert _launch(stack, base=PARENT).parent == PARENT
    assert _launch(stack).parent == PARENT


def test_a_branch_whose_parent_merged_still_accepts_the_parent_it_was_cut_on(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub
) -> None:
    _parent(git, stack.api, hub)
    _open(logger, stack, base=PARENT)
    hub.close(stack.api, PARENT)
    _commit(git, stack.api, "merged.py")
    _open(logger, stack, base=PARENT)

    assert _launch(stack, base=PARENT).parent == PARENT


def test_a_branch_whose_parent_was_cleared_refuses_another_base_and_accepts_the_merged_parent(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub
) -> None:
    _parent(git, stack.api, hub)
    _open(logger, stack, base=PARENT)
    for folder in (stack.api, stack.web):
        if delivery.read_record(folder, CHILD) is not None:
            delivery.update_record(folder, CHILD, parent="")

    with pytest.raises(WorkflowFailed, match=f"stacked on {PARENT}, which merged"):
        _launch(stack, base="story/Q")

    assert _launch(stack, base=PARENT).parent == PARENT
    assert _launch(stack).parent == ""


def test_a_run_alive_on_the_branch_refuses_the_launch_and_names_the_commands(
    stack: Workspace, logger: logging.Logger, tmp_path: Path, hub: Hub
) -> None:
    other = tmp_path / "runs" / "coder-other"
    _beat(other, pid=1, age=5)
    _open(logger, stack, run_dir=str(other))

    with pytest.raises(WorkflowFailed, match="coder-other.*control status.*control stop --wait"):
        _launch(stack, run_dir=str(tmp_path / "runs" / "coder-mine"))


def test_a_run_silent_for_two_minutes_or_ended_counts_as_stopped(
    stack: Workspace, logger: logging.Logger, tmp_path: Path, hub: Hub
) -> None:
    other = tmp_path / "runs" / "coder-other"
    _beat(other, pid=1, age=stacking.LIVE_SECONDS + 30)
    _open(logger, stack, run_dir=str(other))

    assert _launch(stack, run_dir=str(tmp_path / "runs" / "coder-mine")).parent == ""

    _beat(other, pid=1, age=5, terminal="done")

    assert _launch(stack, run_dir=str(tmp_path / "runs" / "coder-mine")).parent == ""


def test_the_launching_process_is_not_a_live_run_of_its_own_directory(
    stack: Workspace, tmp_path: Path, hub: Hub
) -> None:
    mine = tmp_path / "runs" / "coder-mine"
    _beat(mine, pid=os.getpid(), age=1)

    assert _launch(stack, run_dir=str(mine)).parent == ""


def test_a_stacked_cut_takes_the_pr_head_where_the_parent_has_one_and_trunk_elsewhere(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub
) -> None:
    pushed, unpushed = _parent(git, stack.api, hub)

    opened = _open(logger, stack, base=PARENT)
    outcome = branches.branch_code_repos(
        logger,
        branch=CHILD,
        repo_dir=str(stack.api),
        workspace="acme",
        plan=SERVICES,
        base_branch=PARENT,
    )

    assert outcome.branched == ["web"]
    assert _sha(git, stack.api, CHILD) == pushed != unpushed
    assert _sha(git, stack.web, CHILD) == _sha(git, stack.web, "main")
    assert not (Path(opened.worktree) / "local-only.py").exists()
    assert delivery.read_record(stack.api, CHILD) == delivery.Record(parent=PARENT, fork=pushed, run="run")
    web_record = delivery.read_record(stack.web, CHILD)
    assert web_record is not None
    assert web_record.parent == PARENT


def test_a_relaunch_after_the_parent_merged_replays_the_branchs_own_commits_onto_trunk(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub
) -> None:
    _parent(git, stack.api, hub)
    opened = _open(logger, stack, base=PARENT)
    tree = Path(opened.worktree)
    _commit(git, tree, "one.py")
    _commit(git, tree, "two.py")
    hub.close(stack.api, PARENT)
    merged = _commit(git, stack.api, "squashed.py")

    again = _open(logger, stack, base=PARENT)

    assert again.worktree == opened.worktree
    assert again.parked == ""
    assert git(stack.api, "rev-list", "--count", f"main..{CHILD}").stdout.strip() == "2"
    assert git(stack.api, "merge-base", "main", CHILD).stdout.strip() == merged
    assert (tree / "squashed.py").is_file()
    assert not (tree / "parent.py").exists()
    assert delivery.read_record(stack.api, CHILD) == delivery.Record(parent="", fork=merged, run="run", merged_parent=PARENT)


def test_a_branch_with_no_commit_of_its_own_is_cut_again_from_trunk(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub
) -> None:
    _parent(git, stack.api, hub)
    opened = _open(logger, stack, base=PARENT)
    hub.close(stack.api, PARENT)
    merged = _commit(git, stack.api, "squashed.py")

    _open(logger, stack, base=PARENT)

    assert _sha(git, stack.api, CHILD) == merged
    assert (Path(opened.worktree) / "squashed.py").is_file()
    assert delivery.read_record(stack.api, CHILD) == delivery.Record(parent="", fork=merged, run="run", merged_parent=PARENT)


def test_a_replay_that_conflicts_parks_on_the_files_and_the_next_launch_continues_it(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub
) -> None:
    _parent(git, stack.api, hub)
    opened = _open(logger, stack, base=PARENT)
    tree = Path(opened.worktree)
    _commit(git, tree, "clash.txt", "branch\n")
    hub.close(stack.api, PARENT)
    merged = _commit(git, stack.api, "clash.txt", "main\n")

    parked = _open(logger, stack, base=PARENT)

    assert "clash.txt" in parked.parked
    assert stacking.rebase_open(tree)

    stuck = _open(logger, stack, base=PARENT)

    assert "clash.txt" in stuck.parked

    (tree / "clash.txt").write_text("both\n", encoding="utf-8")
    git(tree, "add", "clash.txt")
    done = _open(logger, stack, base=PARENT)

    assert done.parked == ""
    assert not stacking.rebase_open(tree)
    assert (tree / "clash.txt").read_text(encoding="utf-8") == "both\n"
    assert git(stack.api, "rev-list", "--count", f"main..{CHILD}").stdout.strip() == "1"
    record = delivery.read_record(stack.api, CHILD)
    assert record is not None
    assert (record.parent, record.fork) == ("", merged)


def test_a_worktree_whose_folder_is_gone_is_pruned_and_opened_again(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub
) -> None:
    opened = _open(logger, stack)
    shutil.rmtree(opened.worktree)

    again = _open(logger, stack)

    assert again.parked == ""
    assert Path(again.worktree).is_dir()
    assert git(Path(again.worktree), "branch", "--show-current").stdout.strip() == CHILD


def test_a_folder_git_does_not_list_parks_the_run_and_is_never_deleted(
    stack: Workspace, logger: logging.Logger, hub: Hub
) -> None:
    folder = worktree_path(stack.api, CHILD)
    folder.mkdir(parents=True)
    (folder / "mine.txt").write_text("keep\n", encoding="utf-8")

    opened = _open(logger, stack)

    assert str(folder.resolve()) in opened.parked
    assert opened.worktree == ""
    assert (folder / "mine.txt").read_text(encoding="utf-8") == "keep\n"


def test_a_branch_only_origin_holds_is_taken_from_origin_with_its_parent_from_the_pr(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub
) -> None:
    pushed, _ = _parent(git, stack.api, hub)
    git(stack.api, "checkout", "-q", "-b", CHILD, PARENT)
    git(stack.api, "reset", "-q", "--hard", pushed)
    work = _commit(git, stack.api, "child.py")
    git(stack.api, "push", "-q", "origin", CHILD)
    git(stack.api, "checkout", "-q", "main")
    git(stack.api, "branch", "-q", "-D", CHILD)
    hub.open(stack.api, CHILD, work, base=PARENT)

    opened = _open(logger, stack)

    assert _sha(git, stack.api, CHILD) == work
    assert (Path(opened.worktree) / "child.py").is_file()
    assert delivery.read_record(stack.api, CHILD) == delivery.Record(parent=PARENT, fork=pushed, run="run")


def test_a_relaunch_without_a_base_branch_reads_the_parent_from_the_record(
    stack: Workspace, logger: logging.Logger, git: Git, hub: Hub
) -> None:
    pushed, unpushed = _parent(git, stack.api, hub)
    _open(logger, stack, base=PARENT)
    outcome = branches.branch_code_repos(logger, branch=CHILD, repo_dir=str(stack.api), workspace="acme", plan=SERVICES)

    assert outcome.branched == ["web"]
    web_record = delivery.read_record(stack.web, CHILD)
    assert web_record is not None
    assert web_record.parent == PARENT
    assert _sha(git, stack.api, CHILD) == pushed

