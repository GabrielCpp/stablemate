"""What a round judges is what the coder run committed, not the tree the run started from."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from fakes import DOCS, PRODUCTS, commit_all, folder_run
from smoke import git

from paddock.runner import Run
from paddock.tasks import greenfield, tree
from paddock.tasks.delivery import take_delivery
from paddock.tasks.stablemate import TrialError
from workhorse_workflows.coder.run_branch.record import record_cut

FIXTURE = greenfield.Fixture(
    milestone="milestones/m1",
    decision_records="records",
    surfaces=(greenfield.Surface(service="api", service_root="api", repo=PRODUCTS[0]),),
    budget_s={},
    checks=(greenfield.Check(name="built", cmd=f"test -f {PRODUCTS[0]}/feature.py", timeout_s=20.0),),
)


def _run_name(run: Run) -> str:
    return f"coder-{greenfield.phase_run_id(run, 'coder')}"


def _build_on_a_run_branch(run: Run, member: str, rel: str) -> None:
    repo = run.stage / member
    branch = f"run/{greenfield.phase_run_id(run, 'coder')}"
    checkout = tree.trial_config(run, run.stage).parent / f"{member}-work"
    git(repo, "worktree", "add", "--quiet", "-b", branch, str(checkout))
    record_cut(repo, branch, "main", git(repo, "rev-parse", "main"), str(greenfield.runs_dir(run) / _run_name(run)))
    (checkout / rel).write_text("built = 1\n", encoding="utf-8")
    commit_all(checkout, "feat: build it")


def _round(run: Run, monkeypatch: pytest.MonkeyPatch, rc: int) -> None:
    monkeypatch.setattr(greenfield, "stablemate_checkout", lambda _run: run.stage / PRODUCTS[1])
    monkeypatch.setattr(greenfield, "pin_held", lambda _pinned: True)
    monkeypatch.setattr(greenfield, "run_init", lambda *_: None)
    monkeypatch.setattr(greenfield, "run_author", lambda *_: None)
    monkeypatch.setattr(greenfield, "run_coder", lambda *_: None)
    monkeypatch.setattr(greenfield, "latest_phase", lambda *_: {"phase": "coder", "rc": rc})
    object.__setattr__(run, "pinned", None)
    greenfield.run_round(run, FIXTURE)


@pytest.mark.parametrize("rc", [0, 1])
def test_the_gates_and_the_judge_read_what_the_coder_committed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rc: int
) -> None:
    run = folder_run(tmp_path)
    _build_on_a_run_branch(run, PRODUCTS[0], "feature.py")
    _build_on_a_run_branch(run, DOCS, "book.md")
    before = sum(greenfield.git_commits(repo) for repo in greenfield.repos_of(run))

    _round(run, monkeypatch, rc)

    assert '"exit": 0' in (greenfield.build_dir(run) / "gates.json").read_text(encoding="utf-8")
    assert (run.stage / DOCS / "book.md").is_file()
    assert sum(greenfield.git_commits(repo) for repo in greenfield.repos_of(run)) == before + 2


def test_a_finished_coder_run_that_delivered_nothing_fails_the_round(tmp_path: Path) -> None:
    run = folder_run(tmp_path)
    with pytest.raises(TrialError, match="no staged repo records a branch"):
        take_delivery(greenfield.repos_of(run), _run_name(run), finished=True)
    assert take_delivery(greenfield.repos_of(run), _run_name(run), finished=False) == []


def test_each_tree_keeps_its_worktrees_beside_itself(tmp_path: Path) -> None:
    run = folder_run(tmp_path)
    first = tree.trial_config(run, tmp_path / "scratch" / "one" / "desk")
    second = tree.trial_config(run, tmp_path / "scratch" / "two" / "desk")
    folders = [str(tomllib.loads(path.read_text(encoding="utf-8"))["worktree_dir"]) for path in (first, second)]
    assert folders == [str(tmp_path / "scratch" / name / "desk.worktrees") for name in ("one", "two")]
