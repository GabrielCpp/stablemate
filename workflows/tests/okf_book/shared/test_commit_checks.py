"""A book commit meets the commit checks its repo declares, so a book that fails the repo's lint is refused with the finding."""
from __future__ import annotations

import json
import logging
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from workhorse.testing import make_git_repo
from workhorse_workflows.kit import commit_checks
from workhorse_workflows.kit.commit_checks import declared_checks_failure
from workhorse_workflows.okf_book.shared import book_flow
from workhorse_workflows.kit.tools import run_tool

SCRIPT = Path(__file__).resolve().parents[4] / "base-library/library/policies/repo/lint/scripts/check_lint.py"
LINT = f"lint:\n\t@{sys.executable} -m ruff check --no-cache --output-format concise .\n"


def _declares(monkeypatch: pytest.MonkeyPatch, checks: list[str], calls: list[list[str]]) -> None:
    """Stand in for farrier: run each command of *checks* over the paths and answer with those that failed."""

    def _run(
        argv: list[str], cwd: str | Path | None = None, *, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        calls.append(argv)
        paths = argv[argv.index("--json") + 1 :]
        ran = [(check, run_tool([*shlex.split(check), *paths], cwd, env=env)) for check in checks]
        failed = [{"command": check, "output": (done.stderr or done.stdout).strip()} for check, done in ran if done.returncode]
        return subprocess.CompletedProcess(argv, 1 if failed else 0, stdout=json.dumps(failed), stderr="")

    monkeypatch.setattr(commit_checks, "run_tool", _run)


def _lint_check() -> list[str]:
    return [f"{sys.executable} {SCRIPT}"]


def _head(root: Path) -> str:
    return subprocess.run(
        ["git", "log", "-1", "--format=%s"], cwd=str(root), capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def real_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(book_flow, "declared_checks_failure", declared_checks_failure)


def test_a_book_file_with_an_unused_import_is_refused_at_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, real_checks: None
) -> None:
    root = make_git_repo(tmp_path / "acme")
    _declares(monkeypatch, _lint_check(), [])
    _ = (root / "Makefile").write_text(LINT, encoding="utf-8")
    journey = root / "services/x/journeys/read.py"
    journey.parent.mkdir(parents=True)
    _ = journey.write_text("import os\n", encoding="utf-8")

    refusal = book_flow.commit_book_paths(logging.getLogger("test"), root, "docs(x): write the book", ("services/x",))

    assert "F401" in refusal
    assert "services/x/journeys/read.py:1:8" in refusal
    assert _head(root) == "init"


def test_a_book_file_that_passes_the_declared_checks_is_committed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, real_checks: None
) -> None:
    root = make_git_repo(tmp_path / "acme")
    _declares(monkeypatch, _lint_check(), [])
    _ = (root / "Makefile").write_text(LINT, encoding="utf-8")
    journey = root / "services/x/journeys/read.py"
    journey.parent.mkdir(parents=True)
    _ = journey.write_text("x = 1\n", encoding="utf-8")

    refusal = book_flow.commit_book_paths(logging.getLogger("test"), root, "docs(x): write the book", ("services/x",))

    assert (refusal, _head(root)) == ("", "docs(x): write the book")


def test_a_repo_that_declares_no_checks_commits_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, real_checks: None
) -> None:
    root = make_git_repo(tmp_path / "acme")
    calls: list[list[str]] = []
    _declares(monkeypatch, [], calls)
    page = root / "docs/page.md"
    page.parent.mkdir(parents=True)
    _ = page.write_text("x\n", encoding="utf-8")

    refusal = book_flow.commit_book_paths(logging.getLogger("test"), root, "docs: page", ("docs",))

    assert (refusal, _head(root), calls) == (
        "",
        "docs: page",
        [["farrier", "checks", "all", "--repo", str(root), "--since", "HEAD", "--json", "docs/page.md"]],
    )


def _checks(*checks: tuple[str, int]) -> list[str]:
    return [f"{sys.executable} -c 'import sys; sys.stderr.write({json.dumps(said)}); sys.exit({code})'" for said, code in checks]


def _stage_a_page(root: Path) -> None:
    page = root / "docs/page.md"
    page.parent.mkdir(parents=True)
    _ = page.write_text("x\n", encoding="utf-8")


def test_two_failing_checks_out_of_three_are_both_returned_in_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_git_repo(tmp_path / "acme")
    _declares(monkeypatch, _checks(("first said no", 1), ("second is fine", 0), ("third said no", 2)), [])
    _stage_a_page(root)

    refusal = declared_checks_failure(root, "docs: page", ("docs",))

    assert refusal.count("refused the commit") == 2
    assert refusal.index("first said no") < refusal.index("third said no")
    assert "second is fine" not in refusal


def test_one_failing_check_returns_the_text_it_returned_before(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_git_repo(tmp_path / "acme")
    listing = _checks(("first is fine", 0), ("second said no", 1))
    _declares(monkeypatch, listing, [])
    _stage_a_page(root)

    refusal = declared_checks_failure(root, "docs: page", ("docs",))

    command = listing[1]
    assert refusal == f"commit check `{command}` refused the commit:\nsecond said no"


def test_checks_that_all_pass_return_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_git_repo(tmp_path / "acme")
    _declares(monkeypatch, _checks(("one", 0), ("two", 0)), [])
    _stage_a_page(root)

    assert declared_checks_failure(root, "docs: page", ("docs",)) == ""


def test_farrier_gets_the_message_of_the_commit_that_is_not_made_yet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_git_repo(tmp_path / "acme")
    seen: list[dict[str, str] | None] = []

    def _run(argv: list[str], cwd: str | Path | None = None, *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        seen.append(env)
        return subprocess.CompletedProcess(argv, 0, stdout="[]", stderr="")

    monkeypatch.setattr(commit_checks, "run_tool", _run)
    _stage_a_page(root)

    assert declared_checks_failure(root, "docs: page", ("docs",)) == ""
    assert seen == [{commit_checks.COMMAND_ENV: "git commit -m 'docs: page'", commit_checks.CWD_ENV: str(root)}]


def test_checks_that_give_no_verdict_refuse_the_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_git_repo(tmp_path / "acme")

    def _run(argv: list[str], cwd: str | Path | None = None, *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, 1, stdout="", stderr="agents.yml does not parse")

    monkeypatch.setattr(commit_checks, "run_tool", _run)
    _stage_a_page(root)

    assert "agents.yml does not parse" in declared_checks_failure(root, "docs: page", ("docs",))
