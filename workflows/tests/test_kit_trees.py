"""A detached tree of a repository at one commit: added once, kept when right, replaced when stale, removed on demand."""
from __future__ import annotations

from pathlib import Path

import pytest
from git import Repo

from workhorse_workflows.kit.git import open_repo
from workhorse_workflows.kit.trees import add_detached_tree, remove_tree


def git(at: Path, *args: str) -> str:
    return str(open_repo(at).git.execute(["git", *args])).strip()


@pytest.fixture
def source(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "source"
    repo.mkdir()
    Repo.init(repo, initial_branch="main")
    git(repo, "config", "user.email", "a@example.com")
    git(repo, "config", "user.name", "A")
    (repo / "f.txt").write_text("one\n")
    git(repo, "add", "f.txt")
    git(repo, "commit", "-qm", "one")
    first = git(repo, "rev-parse", "HEAD")
    (repo / "f.txt").write_text("two\n")
    git(repo, "commit", "-qam", "two")
    return repo, first, git(repo, "rev-parse", "HEAD")


def test_a_tree_holds_the_commit_asked_for_and_not_the_checkout(source: tuple[Path, str, str], tmp_path: Path) -> None:
    repo, first, _ = source
    dest = tmp_path / "trees" / "a"

    assert add_detached_tree(repo, dest, first) == first

    assert (dest / "f.txt").read_text() == "one\n"
    assert (repo / "f.txt").read_text() == "two\n"


def test_adding_again_keeps_the_tree_and_a_different_commit_replaces_it(source: tuple[Path, str, str], tmp_path: Path) -> None:
    repo, first, second = source
    dest = tmp_path / "t"
    add_detached_tree(repo, dest, first)
    (dest / "marker").write_text("kept")

    add_detached_tree(repo, dest, first)
    assert (dest / "marker").exists()

    add_detached_tree(repo, dest, second)
    assert not (dest / "marker").exists()
    assert (dest / "f.txt").read_text() == "two\n"


def test_removing_a_tree_unregisters_it_and_removing_a_missing_one_is_quiet(source: tuple[Path, str, str], tmp_path: Path) -> None:
    repo, first, _ = source
    dest = tmp_path / "t"
    add_detached_tree(repo, dest, first)

    remove_tree(repo, dest)
    remove_tree(repo, dest)

    assert not dest.exists()
    assert git(repo, "worktree", "list", "--porcelain").count("worktree ") == 1


def test_an_unknown_commit_is_refused(source: tuple[Path, str, str], tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no commit"):
        add_detached_tree(source[0], tmp_path / "t", "f" * 40)
