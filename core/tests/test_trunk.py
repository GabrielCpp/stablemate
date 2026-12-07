"""The trunk lookup: the declared base, origin/HEAD, the remote's HEAD asked once, then local main or master."""

from __future__ import annotations

from pathlib import Path

import pytest

from stablemate_core import manifest, trunk
from stablemate_core.trunk import Trunk
from test_run_checkouts import _git, _out, _repo


@pytest.fixture(autouse=True)
def _fresh(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(trunk, "_asked", set())
    manifest.forget()


def _upstream(tmp_path: Path, head: str) -> Path:
    seed = _repo(tmp_path / "seed")
    _git(seed, "branch", "develop")
    bare = tmp_path / "upstream.git"
    _git(tmp_path, "clone", "--quiet", "--bare", str(seed), str(bare))
    _git(bare, "symbolic-ref", "HEAD", f"refs/heads/{head}")
    return bare


def _clone(tmp_path: Path, bare: Path) -> Path:
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "--quiet", str(bare), str(clone))
    return clone.resolve()


def test_a_checkout_on_a_feature_branch_still_finds_origin_head(tmp_path: Path) -> None:
    clone = _clone(tmp_path, _upstream(tmp_path, "develop"))
    _git(clone, "checkout", "--quiet", "-b", "feature-x")

    assert trunk.trunk(clone) == Trunk(name="develop", ref="origin/develop")


def test_the_declared_base_branch_wins_over_origin_head(tmp_path: Path) -> None:
    clone = _clone(tmp_path, _upstream(tmp_path, "develop"))
    (clone / "agents.yml").write_text("repo:\n  base_branch: main\n", encoding="utf-8")

    assert trunk.trunk(clone) == Trunk(name="main", ref="origin/main")


def test_a_clone_without_origin_head_asks_the_remote_once_and_keeps_its_answer(tmp_path: Path) -> None:
    clone = _clone(tmp_path, _upstream(tmp_path, "develop"))
    _git(clone, "remote", "set-head", "origin", "--delete")

    assert trunk.trunk(clone) == Trunk(name="develop", ref="origin/develop")
    assert _out(clone, "symbolic-ref", "refs/remotes/origin/HEAD") == "refs/remotes/origin/develop"


def test_a_declared_base_branch_the_repository_lacks_gives_way_to_origin_head(tmp_path: Path) -> None:
    clone = _clone(tmp_path, _upstream(tmp_path, "develop"))
    (clone / "agents.yml").write_text("repo:\n  base_branch: release\n", encoding="utf-8")

    assert trunk.trunk(clone) == Trunk(name="develop", ref="origin/develop")


def test_an_unreachable_remote_is_asked_once_then_local_main_answers(tmp_path: Path) -> None:
    repo = _repo(tmp_path / "repo")
    _git(repo, "remote", "add", "origin", str(tmp_path / "missing.git"))
    _git(repo, "checkout", "--quiet", "-b", "feature-x")

    assert trunk.trunk(repo) == Trunk(name="main", ref="main")
    assert trunk._asked == {repo}


def test_a_repository_with_only_master_names_master(tmp_path: Path) -> None:
    repo = _repo(tmp_path / "repo")
    _git(repo, "branch", "-m", "main", "master")

    assert trunk.trunk(repo) == Trunk(name="master", ref="master")


def test_a_repository_nothing_names_has_no_trunk(tmp_path: Path) -> None:
    repo = _repo(tmp_path / "repo")
    _git(repo, "branch", "-m", "main", "trunk-of-its-own")

    assert trunk.trunk(repo) is None


def test_a_folder_outside_git_has_no_trunk(tmp_path: Path) -> None:
    assert trunk.trunk(tmp_path) is None
