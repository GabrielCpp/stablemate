"""Tests for ostler path subcommand (story id → canonical path resolution)."""

from __future__ import annotations

from conftest import EPIC_A, FOO_ID, FOO_STORY, milestones_root, ostler_process, spec_dir, epics_root
import pytest

from ostler import crud
from ostler._vendor.stablemate_core import books, config as core_config
from ostler.cli import main
from ostler.model import load
from ostler.path import epics_root as epics_root_of, resolve_branch, resolve_spec, resolve_story

pytestmark = pytest.mark.usefixtures("minting_root")


def _minted_story(tmp_path):
    """A crud-created story, so it carries a real minted id in epic block and frontmatter."""
    crud.create_epic(load(tmp_path), "e", "E")
    crud.create_story(load(tmp_path), "e", "01-foo", "Foo")
    graph = load(tmp_path)
    found = graph.story_by_slug("01-foo")
    assert found is not None
    return graph, found[1]


def test_resolve_spec_refuses_an_unknown_id(repo):
    with pytest.raises(ValueError, match="no story with id 'CASE-1234'"):
        resolve_spec(load(repo), "CASE-1234")


def test_resolve_spec_refuses_a_slug_and_names_the_id(repo):
    with pytest.raises(ValueError, match=f"story slug, not a story id.*{FOO_ID}"):
        resolve_spec(load(repo), "01-foo")


def test_resolve_spec_keys_by_the_minted_id(tmp_path):
    graph, story = _minted_story(tmp_path)
    assert story.eid
    assert resolve_spec(graph, story.eid) == str(spec_dir(story.eid))


def test_resolve_spec_ignores_a_slug_named_folder_on_disk(tmp_path):
    graph, story = _minted_story(tmp_path)
    (spec_dir("01-foo")).mkdir(parents=True)
    assert resolve_spec(graph, story.eid) == str(spec_dir(story.eid))
    with pytest.raises(ValueError, match=story.eid):
        resolve_spec(graph, "01-foo")


def test_a_story_with_no_id_is_unreachable(repo):
    graph = load(repo)
    graph.epics[0].stories[0].eid = ""
    assert graph.find_story("01-foo") is None
    assert graph.find_story("") is None
    with pytest.raises(ValueError, match="01-foo"):
        resolve_spec(graph, "01-foo")


def test_find_story_answers_only_to_the_minted_id(tmp_path):
    graph, story = _minted_story(tmp_path)
    assert graph.find_story(story.eid) == graph.story_by_slug("01-foo")
    assert graph.find_story("01-foo") is None


def test_resolve_spec_returns_the_id_folder(repo):
    graph = load(repo)
    assert resolve_spec(graph, FOO_ID) == str(spec_dir(FOO_ID))


def test_resolve_story(repo):
    graph = load(repo)
    assert resolve_story(graph, FOO_ID) == str(epics_root() / FOO_STORY)


def test_resolve_story_refuses_a_slug(repo):
    with pytest.raises(ValueError, match=FOO_ID):
        resolve_story(load(repo), "01-foo")


def test_path_branch_names_the_story_branch_by_id(repo):
    assert resolve_branch(load(repo), FOO_ID) == f"story/{FOO_ID}"


def test_path_branch_names_the_epic_branch_by_id(repo):
    assert resolve_branch(load(repo), EPIC_A) == f"epic/{EPIC_A}"
    assert resolve_branch(load(repo), EPIC_A, epic=True) == f"epic/{EPIC_A}"


def test_path_branch_with_epic_names_the_epic_of_a_story(repo):
    assert resolve_branch(load(repo), FOO_ID, epic=True) == f"epic/{EPIC_A}"


def test_path_branch_names_the_milestone_branch_by_id(repo, minting_root):
    made = crud.create_milestone(load(repo), "ms", "Ms")

    assert resolve_branch(load(repo), "ms") == f"milestone/{made.entity_id}"
    assert resolve_branch(load(repo), made.entity_id) == f"milestone/{made.entity_id}"


def test_path_branch_refuses_a_slug(repo):
    with pytest.raises(ValueError, match="01-foo"):
        resolve_branch(load(repo), "01-foo")


def test_path_spec_cli_refuses_a_slug_with_the_id_hint(repo):
    done = ostler_process(repo, "path", "spec", "01-foo")
    assert done.returncode == 1
    assert FOO_ID in done.stdout + done.stderr


def test_epics_live_at_the_artifacts_top_level_for_a_repo_outside_every_workspace(repo):
    assert epics_root_of(load(repo)) == epics_root()
    assert not (repo / "docs/epics").exists()


def test_epics_live_at_the_artifacts_top_level_for_a_workspace_member(tmp_path, monkeypatch):
    from ostler._vendor.stablemate_core import config as core_config

    member = tmp_path / "code" / "api-service"
    member.mkdir(parents=True)
    config = tmp_path / "home.toml"
    config.write_text(f'[workspaces]\nacme = ["{member}"]\n')
    monkeypatch.setenv(core_config.CONFIG_PATH_ENV, str(config))

    graph = load(member)

    assert epics_root_of(graph) == epics_root()
    assert graph.root == epics_root().parent


def test_path_notes_names_the_repository_folder_and_creates_nothing(tmp_path, capsys):
    code = main(["-C", str(tmp_path), "path", "notes", "scratch-pad"])

    expected = core_config.resolve_artifacts_dir() / "notes" / core_config.repository_name(tmp_path) / "scratch-pad"
    assert code == 0
    assert capsys.readouterr().out.strip() == str(expected)
    assert not expected.exists()
    assert not expected.parent.exists()


def test_path_notes_of_a_story_id_prints_its_notes_file(tmp_path, capsys):
    graph, story = _minted_story(tmp_path)
    capsys.readouterr()
    assert story.story_md is not None

    code = main(["-C", str(tmp_path), "path", "notes", story.eid])

    assert code == 0
    assert capsys.readouterr().out.strip() == str(story.story_md.parent / "notes.md")


def test_path_milestone_names_the_folder_of_the_slug(tmp_path, capsys):
    graph = load(tmp_path)
    assert crud.create_milestone(graph, "ms", "Ms").ok
    capsys.readouterr()

    code = main(["-C", str(tmp_path), "path", "milestone", "ms"])

    assert code == 0
    assert capsys.readouterr().out.strip() == str(milestones_root(tmp_path) / "0001-ms")


def test_path_milestone_refuses_an_unknown_slug_naming_the_create_command(tmp_path, capsys):
    code = main(["-C", str(tmp_path), "path", "milestone", "ghost"])

    assert code == 1
    assert "create it with `ostler create milestone`" in capsys.readouterr().out


def test_path_manual_names_the_file_in_the_product_and_creates_nothing(tmp_path, capsys):
    code = main(["-C", str(tmp_path), "path", "manual", "map-pack"])

    home = books.manuals_home(tmp_path)
    assert home is not None
    expected = home / "map-pack.md"
    assert code == 0
    assert capsys.readouterr().out.strip() == str(expected)
    assert expected.parent.name == "manuals"
    assert not expected.parent.exists()


def test_path_systems_names_the_folder_beside_the_service_books_and_creates_nothing(tmp_path, capsys):
    code = main(["-C", str(tmp_path), "path", "systems"])

    expected = books.systems_home(tmp_path)
    assert code == 0
    assert capsys.readouterr().out.strip() == str(expected)
    assert expected.name == "systems"
    assert expected.parent == books.book_home(tmp_path) / books.service_folder(tmp_path, "systems").rsplit("/", 1)[0]
    assert not expected.exists()


def test_path_manual_refuses_a_slug_that_is_not_kebab_case(tmp_path, capsys):
    code = main(["-C", str(tmp_path), "path", "manual", "../Escape"])

    assert code == 1
    assert "kebab-case" in capsys.readouterr().out
