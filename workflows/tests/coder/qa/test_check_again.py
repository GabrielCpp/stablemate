"""What a second check of the same work keeps from the first, and what it refuses."""
from __future__ import annotations

from pathlib import Path

from workhorse_workflows.coder.qa.check import close_check, open_check, prove_tests
from workhorse_workflows.coder.qa.value import StackTarget
from workhorse_workflows.coder.run_branch.leftover import snapshot_worktree_state

from coder.qa.test_check import CRITERIA, LOG, RED, TEST, _defect, _git, _open, _prove, _proven, _result, app, spec

__all__ = ["app", "spec"]


def test_a_defect_shown_before_stays_while_its_test_fails(app: Path, spec: Path) -> None:
    _proven(app, spec)
    close_check(LOG, str(spec))
    _open(app, spec)

    assert [defect.issue for defect in _prove(app, spec, _result()).record.defects] == ["the total leaves a part out"]


def test_a_defect_shown_before_goes_once_its_test_passes(app: Path, spec: Path) -> None:
    _proven(app, spec)
    close_check(LOG, str(spec))
    (app / "app.py").write_text("def total(a, b):\n    return a + b\n", encoding="utf-8")
    _git(app, "commit", "-qam", "fix: add both parts")
    _open(app, spec)

    assert _prove(app, spec, _result()).record.defects == []


def test_an_open_check_of_another_run_starts_from_the_commit_of_today(app: Path, spec: Path) -> None:
    first = open_check(LOG, str(spec), CRITERIA, run="one", repo_dir=str(app))
    (app / "more.py").write_text("x = 1\n", encoding="utf-8")
    _git(app, "add", "more.py")
    _git(app, "commit", "-qm", "feat: add more")

    assert open_check(LOG, str(spec), CRITERIA, run="one", repo_dir=str(app)).built == first.built
    assert open_check(LOG, str(spec), CRITERIA, run="two", repo_dir=str(app)).built == {str(app.resolve()): _git(app, "rev-parse", "HEAD")}


def test_a_test_file_a_person_had_changed_is_not_committed_for_them(app: Path, spec: Path) -> None:
    (app / TEST).write_text("# mine\n", encoding="utf-8")
    before = snapshot_worktree_state(LOG, repo_dir=str(app)).entries
    _open(app, spec)
    (app / TEST).write_text(RED, encoding="utf-8")

    proof = prove_tests(LOG, str(spec), _result(_defect(app)), [], StackTarget(), preexisting=before, repo_dir=str(app))

    assert "held changes no commit carries before this check started" in proof.refused
    assert _git(app, "log", "--format=%s") == "feat: add totals"


def test_a_file_that_was_staged_or_deleted_before_the_check_is_not_blamed_on_it(app: Path, spec: Path) -> None:
    (app / "staged.py").write_text("x = 1\n", encoding="utf-8")
    _git(app, "add", "staged.py")
    (app / "conftest.py").unlink()
    before = snapshot_worktree_state(LOG, repo_dir=str(app)).entries
    _open(app, spec)

    assert prove_tests(LOG, str(spec), _result(), [], StackTarget(), preexisting=before, repo_dir=str(app)).refused == ""


def test_a_product_file_changed_during_the_check_is_named(app: Path, spec: Path) -> None:
    _open(app, spec)
    (app / "app.py").write_text("def total(a, b):\n    return a + b\n", encoding="utf-8")

    assert _prove(app, spec, _result()).changed == [f"{app.resolve()}/app.py"]


def test_a_defect_shown_before_follows_its_criterion_to_its_new_number(app: Path, spec: Path) -> None:
    _proven(app, spec)
    close_check(LOG, str(spec))

    assert [defect.number for defect in _open(app, spec, ["A total rounds up.", *CRITERIA]).defects] == [2]
