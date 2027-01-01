"""Since-base and layered SOURCES book-check tests against a real git repository."""
from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

from coder.qa.test_real_repository import (
    NEW_FORM,
    NEW_FORM_ENDPOINT,
    Git,
    _changed_new_form_book,
    _commit,
    _write,
)
from workhorse_workflows.coder.qa import nodes as book_nodes
from workhorse_workflows.coder.qa.value import BookPlay


def test_book_check_catches_stale_claims_via_since_base_without_story_trailer(
    repo: Path, git: Git, logger: logging.Logger
) -> None:
    _write(repo, "services/__init__.py", "")
    _write(repo, "services/acme/__init__.py", "")
    _write(repo, "services/acme/n/__init__.py", "")
    _write(repo, "services/acme/stack/stack.yml", "services:\n  n:\n    about: the service itself\n    address: n\n")
    _write(repo, "services/acme/n/service.py", NEW_FORM)
    _write(repo, "services/acme/n/notes.py", NEW_FORM_ENDPOINT)
    _write(repo, "src/n/notes.py", "def list_notes():\n    return []\n")
    _commit(git, repo, "chore: add the book", "services", "src")
    subprocess.run([sys.executable, "-m", "ostler.book", "stamp", "services.acme.n", "--app", ".", "--audited"], cwd=repo, check=True, capture_output=True)
    _commit(git, repo, "chore: stamp the book", "services")
    git(repo, "checkout", "-qb", "story-no-trailer")
    _write(repo, "src/n/notes.py", "def list_notes():\n    return [2]\n")
    _commit(git, repo, "feat: change n without trailer", "src/n/notes.py")

    unread = book_nodes.book_check(logger, "acme", repo_dir=str(repo), story="S-1", story_slug="s-1")
    assert unread.exit_code == 1, unread
    assert "--since" in unread.output and "still lists claims to read" in unread.output and "ListNotes" in unread.output, unread

    subprocess.run([sys.executable, "-m", "ostler.book", "stamp", "services.acme.n", "ListNotes", "--app", "."], cwd=repo, check=True, capture_output=True)
    read = book_nodes.book_check(logger, "acme", repo_dir=str(repo), story="S-1", story_slug="s-1")
    assert read.exit_code == 0, read


def test_book_check_checks_layered_sources_book_with_story_and_since(
    repo: Path, git: Git, logger: logging.Logger
) -> None:
    _changed_new_form_book(repo, git)
    (repo / "services" / "acme" / "n" / "STAMPS").unlink()
    _write(repo, "services/acme/n/service.py", "from ostler.words import *\n")
    _write(repo, "services/acme/n/SOURCES", "notes.py  src/n/notes.py::list_notes  deadbeef\n")
    _commit(git, repo, "chore: switch to layered book", "services")
    asked: list[list[str]] = []

    def ask(argv: list[str], cwd: Path) -> BookPlay:
        asked.append(argv)
        if "stale" in argv:
            return BookPlay(exit_code=1, output="services.acme.n: notes.py changed\nservices.acme.n: 1 to fix\n")
        return BookPlay(exit_code=0, output="")

    unread_story = book_nodes.book_check(logger, "acme", repo_dir=str(repo), story="S-1", story_slug="s-1", ask=ask)
    assert unread_story.exit_code == 1, unread_story
    assert "--story" in unread_story.output and "still lists claims to read" in unread_story.output, unread_story
    assert any("check" in argv and "--app" not in argv for argv in asked), asked
    assert any("stale" in argv and "--story" in argv for argv in asked), asked

    git(repo, "checkout", "-qb", "story-layered-no-trailer")
    _write(repo, "src/n/notes.py", "def list_notes():\n    return [3]\n")
    _commit(git, repo, "feat: change n without trailer", "src/n/notes.py")
    asked.clear()

    unread_since = book_nodes.book_check(logger, "acme", repo_dir=str(repo), story="S-2", story_slug="s-2", ask=ask)
    assert unread_since.exit_code == 1, unread_since
    assert "--since" in unread_since.output and "still lists claims to read" in unread_since.output, unread_since
    assert any("check" in argv and "--app" not in argv for argv in asked), asked
    assert any("stale" in argv and "--since" in argv for argv in asked), asked


def test_book_check_fails_on_non_stale_exit_code_from_since(
    repo: Path, git: Git, logger: logging.Logger
) -> None:
    _changed_new_form_book(repo, git)
    git(repo, "checkout", "-qb", "story-stale-error")
    _write(repo, "src/n/notes.py", "def list_notes():\n    return [4]\n")
    _commit(git, repo, "feat: change n without trailer", "src/n/notes.py")

    def ask(argv: list[str], cwd: Path) -> BookPlay:
        if "stale" in argv:
            return BookPlay(exit_code=2, output="error: bad base\n")
        return BookPlay(exit_code=0, output="")

    failed = book_nodes.book_check(logger, "acme", repo_dir=str(repo), story="S-2", story_slug="s-2", ask=ask)

    assert failed.exit_code == 2, failed
    assert "--since" in failed.output and "exited 2" in failed.output and "error: bad base" in failed.output, failed
