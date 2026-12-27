"""The questions of one QA pass, answered by one process."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import logging
import sys
from pathlib import Path
from typing import Any

import pytest

from coder.qa.test_real_repository import Git, _write, books
from workhorse_workflows.coder.qa import asking
from workhorse_workflows.coder.qa.asking import one_process, read_books
from workhorse_workflows.coder.qa.nodes import ENVIRONMENT_EXIT, book_check, book_plan, covered_services, stamp_books_verified

__all__ = ["books"]

pytestmark = pytest.mark.one_process


def test_one_process_reads_the_books_as_separate_commands_do(books: Path, logger: logging.Logger, tmp_path: Path) -> None:
    spec, report = str(tmp_path), tmp_path / "qa" / "book" / "b-affected.json"
    checks = {name: book_check(logger, name, repo_dir=str(books), story="S-1") for name in ("a", "b")}
    plan, selected = book_plan(logger, "b", spec, "s-1", "S-1", str(books)), report.read_text(encoding="utf-8")
    report.unlink()

    checked = read_books(logger, ["a", "b"], spec, "s-1", "S-1", str(books))
    read = read_books(logger, ["a", "b"], spec, "s-1", "S-1", str(books), checked=False)

    assert checked.checks == checks
    assert read.plans["b"] == plan and plan.changed == 1
    assert report.read_text(encoding="utf-8") == selected


def test_a_red_check_ends_the_reading_before_any_selection(books: Path, logger: logging.Logger, tmp_path: Path) -> None:
    _write(books, "services/a/service.py", "raise ValueError('broken book')\n")

    read = read_books(logger, ["a", "b"], str(tmp_path), "s-1", "S-1", str(books))

    assert read.checks["a"].exit_code and "broken book" in read.checks["a"].output
    assert list(read.checks) == ["a", "b"]
    assert read.plans == {} and read.decisions == {}


def test_a_process_that_dies_is_a_failure_of_the_environment(tmp_path: Path) -> None:
    dies = [sys.executable, "-c", "import sys; sys.stdin.readline(); sys.exit('out of memory')"]

    with one_process(dies) as ask:
        first = ask(["python", "-m", "ostler.book", "check", "services.a"], tmp_path)
        second = ask(["python", "-m", "ostler.book", "check", "services.b"], tmp_path)

    assert first.exit_code == second.exit_code == ENVIRONMENT_EXIT
    assert "out of memory" in first.output and "code 1" in first.output


def test_a_service_the_story_names_is_not_asked_whether_the_change_touched_it(
    books: Path, git: Git, logger: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []
    starts = 0
    real = asking.one_process

    @contextmanager
    def spy(command: list[str] | None = None) -> Iterator[Any]:
        nonlocal starts
        starts += 1
        with real(command) as ask:
            def record(argv: list[str], cwd: Path, whole: bool = False) -> Any:
                asked.append(argv[argv.index("stale") + 1])
                return ask(argv, cwd, whole=whole)
            yield record

    monkeypatch.setattr(asking, "one_process", spy)
    covered = covered_services(logger, ["b"], str(books), "s-1", "S-1")

    assert covered.services == ["b"]
    assert starts == 1
    assert "services.b" not in asked and "services.a" in asked


def test_stamp_books_verified_batches_commands_in_one_process(
    books: Path, logger: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    commands: list[tuple[str, str]] = []
    starts = 0
    real = asking.one_process

    @contextmanager
    def spy(command: list[str] | None = None) -> Iterator[Any]:
        nonlocal starts
        starts += 1
        with real(command) as ask:
            def record(argv: list[str], cwd: Path, whole: bool = False) -> Any:
                idx = argv.index("ostler.book")
                commands.append((argv[idx + 1], argv[idx + 2]))
                return ask(argv, cwd, whole=whole)
            yield record

    monkeypatch.setattr(asking, "one_process", spy)
    played = stamp_books_verified(logger, ["a", "b"], story_slug="s-1", story_id="S-1", repo_dir=str(books))

    assert played.exit_code == 0, played.output
    assert starts == 1
    assert ("stale", "services.a") in commands
    assert ("stale", "services.b") in commands
    assert ("verified", "services.b") in commands


def test_read_books_and_stamp_skip_spawning_a_process_when_no_services(
    books: Path, logger: logging.Logger, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    starts = 0

    @contextmanager
    def fail(command: list[str] | None = None) -> Iterator[Any]:
        nonlocal starts
        starts += 1
        yield

    monkeypatch.setattr(asking, "one_process", fail)

    assert read_books(logger, [], str(tmp_path), "s-1", "S-1", str(books)).checks == {}
    assert stamp_books_verified(logger, [], story_slug="s-1", story_id="S-1", repo_dir=str(books)).exit_code == 0
    assert starts == 0
