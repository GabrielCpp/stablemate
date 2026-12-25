"""The questions of one QA pass, answered by one process."""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

import pytest

from coder.qa.test_real_repository import Git, _write, books
from workhorse_workflows.coder.qa import nodes
from workhorse_workflows.coder.qa.asking import one_process, read_books
from workhorse_workflows.coder.qa.nodes import ENVIRONMENT_EXIT, book_check, book_plan, covered_services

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
    real = nodes.run_tool

    def spy(argv: list[str], **kwargs: Any) -> Any:
        asked.append(argv[argv.index("stale") + 1])
        return real(argv, **kwargs)

    monkeypatch.setattr(nodes, "run_tool", spy)
    covered = covered_services(logger, ["b"], str(books), "s-1", "S-1")

    assert covered.services == ["b"]
    assert "services.b" not in asked and "services.a" in asked
