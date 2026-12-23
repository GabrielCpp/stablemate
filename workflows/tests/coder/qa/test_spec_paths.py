"""The book files a specification changed are named whether its turn committed them or left them."""
from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from workhorse_workflows.coder.qa import nodes as book_nodes

Git = Callable[..., Any]

HOME = "services/a/home.py"
OTHER = "services/a/other.py"


def _write(root: Path, rel: str, text: str) -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _commit(git: Git, root: Path, message: str, *paths: str) -> None:
    git(root, "add", *paths)
    git(root, "commit", "-qm", message, "--", *paths)


@pytest.fixture
def book(repo: Path, git: Git) -> Path:
    for rel in ("services/__init__.py", "services/a/__init__.py", "services/a/service.py", HOME, OTHER):
        _write(repo, rel, "")
    _commit(git, repo, "chore: add the book", "services")
    _write(repo, OTHER, "one\n")
    _commit(git, repo, "docs: specify another story\n\nStory: S-0", OTHER)
    return repo


def _changed(book: Path, logger: logging.Logger) -> list[str]:
    return book_nodes.changed_book_paths(logger, ["a"], [], "s-1", "S-1", repo_dir=str(book)).paths


def test_a_book_file_the_turn_committed_itself_is_named(book: Path, git: Git, logger: logging.Logger) -> None:
    _write(book, HOME, "one\n")
    _write(book, "src/a.py", "one\n")
    _commit(git, book, "docs: specify the story\n\nStory: S-1", HOME, "src/a.py")
    assert _changed(book, logger) == [HOME]


def test_a_file_both_committed_and_edited_again_is_named_once(book: Path, git: Git, logger: logging.Logger) -> None:
    _write(book, HOME, "one\n")
    _commit(git, book, "docs: specify the story\n\nStory: S-1", HOME)
    _write(book, HOME, "two\n")
    assert _changed(book, logger) == [HOME]


def test_the_commits_of_another_story_are_left_out(book: Path, logger: logging.Logger) -> None:
    assert _changed(book, logger) == []
