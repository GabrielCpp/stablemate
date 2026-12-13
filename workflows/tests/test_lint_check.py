"""The lint policy's commit check refuses a commit while the repository's `make lint` fails."""
from __future__ import annotations

from pathlib import Path

from _staged import run_check, stage
from workhorse.testing import make_git_repo

SCRIPT = Path(__file__).resolve().parents[2] / "base-library/library/policies/repo/lint/scripts/check_lint.py"


def test_a_failing_lint_target_refuses_the_commit_with_its_output(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    stage(root, "Makefile", "lint:\n\t@echo 'a.py:1:8: F401'\n\t@exit 1\n")

    ran = run_check(SCRIPT, root)

    assert ran.returncode == 1
    assert "a.py:1:8: F401" in ran.stderr


def test_a_passing_lint_target_lets_the_commit_through(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    stage(root, "Makefile", "lint:\n\t@echo clean\n")

    ran = run_check(SCRIPT, root)

    assert (ran.returncode, ran.stderr) == (0, "")


def test_the_paths_a_commit_names_are_not_handed_to_make(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    stage(root, "Makefile", "lint:\n\t@echo clean\n")

    assert run_check(SCRIPT, root, "docs/page.md").returncode == 0


def test_a_repository_without_a_lint_target_is_refused(tmp_path: Path) -> None:
    root = make_git_repo(tmp_path / "acme")
    stage(root, "Makefile", "test:\n\t@echo clean\n")

    ran = run_check(SCRIPT, root)

    assert ran.returncode == 1
    assert "lint" in ran.stderr
