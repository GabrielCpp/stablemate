"""A story keeps its spec in its own folder on the shelf, ``<story folder>/spec``."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from ostler import crud, layout
from ostler.cli import main
from ostler.model import load
from ostler.path import resolve_spec_arg, spec_dir_in

from conftest import EPIC_A, FOO_ID, epics_root, spec_dir


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=repo, check=True, capture_output=True,
    )


def _shelf() -> Path:
    return Path(os.environ["STABLEMATE_ARTIFACTS_DIR"]).resolve()


def test_a_story_spec_folder_sits_in_its_story_folder(repo: Path):
    assert spec_dir_in(repo, FOO_ID) == epics_root() / EPIC_A / "stories" / FOO_ID / "spec"
    assert not spec_dir(FOO_ID).is_relative_to(repo.resolve())


def test_a_repo_and_its_worktree_find_one_spec_folder(repo: Path, tmp_path_factory):
    (repo / "README.md").write_text("a book\n", encoding="utf-8")
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    tree = tmp_path_factory.mktemp("elsewhere") / "wt"
    _git(repo, "worktree", "add", "-q", str(tree))

    assert spec_dir_in(tree, FOO_ID) == spec_dir_in(repo, FOO_ID) == spec_dir(FOO_ID)


def test_path_spec_prints_the_story_spec_folder(repo: Path, capsys):
    assert main(["-C", str(repo), "path", "spec", FOO_ID]) == 0

    printed = Path(capsys.readouterr().out.strip())
    assert printed == spec_dir(FOO_ID)
    assert not printed.is_relative_to(repo.resolve())


def test_create_spec_writes_into_the_story_folder(repo: Path):
    assert main(["-C", str(repo), "create", "spec", FOO_ID, "plan.md"]) == 0

    assert (spec_dir(FOO_ID) / "plan.md").is_file()
    assert not (_shelf() / "specs").exists()


def test_a_spec_argument_resolves_as_typed_then_as_a_story_id_then_under_the_repo(repo: Path):
    absolute = repo / "elsewhere/01-foo"
    assert resolve_spec_arg(repo, absolute) == absolute
    assert resolve_spec_arg(repo, Path(FOO_ID)) == spec_dir(FOO_ID)
    assert resolve_spec_arg(repo, Path("legacy/01-foo")) == repo / "legacy/01-foo"


@pytest.mark.usefixtures("minting_root")
def test_a_spec_left_in_specs_refuses_until_layout_apply_moves_it_into_its_story(tmp_path: Path):
    assert crud.create_epic(load(tmp_path), "accounts", "Accounts").ok
    story = crud.create_story(load(tmp_path), "accounts", "sign-in", "Sign in")
    old = _shelf() / "specs" / story.entity_id
    old.mkdir(parents=True)
    (old / "plan.md").write_text("---\ntype: spec.plan\n---\n# Plan\n", encoding="utf-8")
    (_shelf() / "specs" / "no-such-story").mkdir()

    with pytest.raises(layout.LayoutMoveRequired, match="ostler layout apply"):
        load(tmp_path)

    done, refused = layout.apply(_shelf())

    assert refused == []
    assert len(done) == 1 and done[0].startswith(f"specs/{story.entity_id} -> ")
    moved = Path(load(tmp_path).doc_roots["epics"]).glob(f"*/stories/{story.entity_id}/spec/plan.md")
    assert len(list(moved)) == 1
    assert (_shelf() / "specs" / "no-such-story").is_dir()
    assert layout.apply(_shelf()) == ([], [])


@pytest.mark.usefixtures("minting_root")
def test_layout_apply_leaves_a_spec_whose_story_already_has_one(tmp_path: Path):
    assert crud.create_epic(load(tmp_path), "accounts", "Accounts").ok
    story = crud.create_story(load(tmp_path), "accounts", "sign-in", "Sign in")
    (_shelf() / "specs" / story.entity_id).mkdir(parents=True)
    kept = next((_shelf() / "epics").glob(f"*/stories/{story.entity_id}")) / "spec"
    kept.mkdir()

    done, refused = layout.apply(_shelf())

    assert done == []
    assert refused == [f"specs/{story.entity_id}: {kept.relative_to(_shelf())} already exists"]
