"""Tests for kit.workspace.resolve_workspace's single-repo fallback branch."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from workhorse_workflows.kit import credentials
from workhorse_workflows.kit.paths import find_book_root, find_docs_root
from workhorse_workflows.kit.workspace import _network_git, checkout_workspace, resolve_workspace


def test_resolve_workspace_uses_the_repo_dir_argument_over_cwd():
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as elsewhere:
        repo_dir = Path(tmp) / "acme"
        repo_dir.mkdir()

        with patch("workhorse_workflows.kit.workspace.Path.cwd", return_value=Path(elsewhere)):
            repos = resolve_workspace(repo_dir=str(repo_dir))

        assert "acme" in repos
        assert repos["acme"]["path"] == str(repo_dir.resolve())


def test_resolve_workspace_falls_back_to_cwd_without_a_repo_dir():
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir = Path(tmp) / "acme"
        repo_dir.mkdir()

        with patch("workhorse_workflows.kit.workspace.Path.cwd", return_value=repo_dir):
            repos = resolve_workspace()

        assert "acme" in repos
        assert repos["acme"]["path"] == str(repo_dir.resolve())


def test_a_repo_named_in_its_agents_yml_answers_to_that_name():
    """A checkout under another directory name, such as a worktree, keeps the name farrier installs its skills under."""
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir = Path(tmp) / "acme-worktree"
        repo_dir.mkdir()
        (repo_dir / "agents.yml").write_text("repo:\n  name: Globex_App\n", encoding="utf-8")

        repos = resolve_workspace(repo_dir=str(repo_dir))

        assert list(repos) == ["globex-app"]


def test_a_repo_with_no_name_in_its_agents_yml_is_named_by_its_directory():
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir = Path(tmp) / "Acme_Web"
        repo_dir.mkdir()
        (repo_dir / "agents.yml").write_text("repo:\n  support_email: team@example.com\n", encoding="utf-8")

        repos = resolve_workspace(repo_dir=str(repo_dir))

        assert list(repos) == ["acme-web"]


def _home_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, members: dict[str, Path]) -> None:
    config = tmp_path / "home-config.toml"
    entries = ", ".join(f'{{ path = "{path}", name = "{name}" }}' for name, path in members.items())
    config.write_text(f"[workspaces]\nacme = [{entries}]\n", encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(config))


def test_a_named_workspace_resolves_to_its_members(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    api = tmp_path / "api-service"
    web = tmp_path / "web-app"
    api.mkdir()
    web.mkdir()
    (web / "agents.yml").write_text("template:\n  stack: web\n", encoding="utf-8")
    _home_config(tmp_path, monkeypatch, {"api-service": api, "web-app": web})

    repos = resolve_workspace("acme", repo_dir=str(tmp_path / "elsewhere"))

    assert list(repos) == ["api-service", "web-app"]
    assert repos["api-service"]["path"] == str(api.resolve())
    assert repos["web-app"]["template"] == {"stack": "web"}


def test_an_unknown_workspace_name_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _home_config(tmp_path, monkeypatch, {"api-service": tmp_path})

    with pytest.raises(ValueError, match="acme"):
        resolve_workspace("globex")


def test_the_docs_root_is_the_artifacts_dir_while_a_workspace_is_active(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    repo = tmp_path / "acme"
    repo.mkdir()
    artifacts = tmp_path / "artifacts"
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(artifacts))
    config = tmp_path / "home.toml"
    monkeypatch.setenv("STABLEMATE_CONFIG", str(config))
    config.write_text("")
    assert Path(find_docs_root(str(repo))) == repo.resolve()

    config.write_text(f'[workspaces]\nacme = ["{repo}"]\n')

    assert Path(find_docs_root(str(repo))).resolve() == artifacts.resolve()


def test_the_clone_helper_receives_the_token_through_gits_environment(tmp_path: Path):
    before = dict(os.environ)
    request = tmp_path / "request"
    request.write_text("protocol=https\nhost=github.com\n\n")

    git = _network_git("secret")
    with request.open() as stdin:
        answer = git.credential("fill", istream=stdin)

    assert "password=secret" in answer
    assert git.environment()["GH_TOKEN"] == "secret"
    assert dict(os.environ) == before


def test_the_clone_helper_needs_no_token_for_a_public_or_local_clone():
    assert "GH_TOKEN" not in _network_git("").environment()


def test_a_clone_reads_the_token_from_the_named_secret_and_leaves_the_process_environment_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    source = tmp_path / "source"
    source.mkdir()
    for args in (["init", "-q", "-b", "main"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "x"]):
        subprocess.run(["git", "-C", str(source), *args], check=True)
    asked: list[str] = []
    monkeypatch.setattr(credentials, "secret_value", lambda name, field="password": asked.append(name) or "stored-token")
    before = dict(os.environ)

    checkout_workspace(
        workspace_root=tmp_path / "ws", repo_url=str(source), repo_name="acme", token_secret="github-token"
    )

    assert asked == ["github-token"]
    assert (tmp_path / "ws" / "acme" / ".git").exists()
    assert dict(os.environ) == before


def test_only_base_branch_of_the_repo_section_reaches_the_repo_info(tmp_path: Path) -> None:
    (tmp_path / "agents.yml").write_text(
        "repo:\n  name: acme\n  base_branch: develop\n  qa_mode: gui\n  path: ignored\n",
        encoding="utf-8",
    )

    info = resolve_workspace(repo_dir=str(tmp_path))["acme"]

    assert info["base_branch"] == "develop"
    assert "qa_mode" not in info
    assert "name" not in info
    assert info["path"] == str(tmp_path.resolve())


def test_base_branch_from_repo_reaches_the_trunk_lookup(tmp_path: Path) -> None:
    from workhorse_workflows.coder.run_branch.branch import resolve_trunk

    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "init"],
        check=True,
    )
    subprocess.run(["git", "-C", str(tmp_path), "branch", "release"], check=True)
    (tmp_path / "agents.yml").write_text(
        "repo:\n  name: acme\n  base_branch: release\n", encoding="utf-8"
    )

    assert resolve_trunk(tmp_path) == "release"


def test_find_book_root_of_a_lone_repository_is_the_artifacts_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    repo = tmp_path / "acme"
    (repo / ".git").mkdir(parents=True)
    artifacts = tmp_path / "book-home"
    artifacts.mkdir()
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(artifacts))

    assert find_book_root(str(repo)) == artifacts

    (repo / "agents.yml").write_text("book:\n  home: repo\n", encoding="utf-8")

    assert find_book_root(str(repo)) == repo.resolve()


def test_find_book_root_refuses_a_repository_holding_an_unmoved_book(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from workhorse._vendor.stablemate_core import books

    repo = tmp_path / "acme"
    (repo / ".git").mkdir(parents=True)
    module = repo / "services" / "api" / "service.py"
    module.parent.mkdir(parents=True)
    module.write_text("from ostler.book import Service\n", encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(tmp_path / "book-home"))

    with pytest.raises(books.UnmovedBook):
        find_book_root(str(repo))
