"""The review reads the run branch's book worktree beside the plan's code repos."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest
from workhorse_workflows.coder.dev import result_check as review
from workhorse_workflows.coder.dev.result_check import resolve_review_context


@pytest.fixture
def book(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    found = tmp_path / "artifacts-feat-m1"
    found.mkdir()
    monkeypatch.setattr(review, "book_worktree", lambda branch: found if branch == "feat/m1" else None)
    return found


def test_the_run_branchs_book_worktree_joins_the_repos_the_review_reads(
    repo: Path, book: Path, logger: logging.Logger
) -> None:
    context = resolve_review_context(logger, repo="acme", repo_dir=str(repo), branch="feat/m1")

    assert str(book) in context.affected_repo_paths


@pytest.mark.parametrize("branch", ["", "feat/other"])
def test_no_book_worktree_joins_without_a_branch_that_has_one(
    repo: Path, book: Path, logger: logging.Logger, branch: str
) -> None:
    context = resolve_review_context(logger, repo="acme", repo_dir=str(repo), branch=branch)

    assert str(book) not in context.affected_repo_paths
