"""Tests for `services/<repo>/product.yml` binding and branch-worktree `product_home` resolution."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from stablemate_core import books


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _init_git(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "commit.gpgsign", "false")


def test_repo_product_and_product_repositories_round_trip(tmp_path: Path) -> None:
    artifacts = tmp_path / "artifacts"
    (artifacts / "services" / "mobile_app").mkdir(parents=True)
    (artifacts / "services" / "api_service").mkdir(parents=True)
    (artifacts / "services" / "other_app").mkdir(parents=True)
    (artifacts / "services" / "mobile_app" / books.PRODUCT_BINDING_FILE).write_text("product: acme\n", encoding="utf-8")
    (artifacts / "services" / "api_service" / books.PRODUCT_BINDING_FILE).write_text("product: acme\n", encoding="utf-8")
    (artifacts / "services" / "other_app" / books.PRODUCT_BINDING_FILE).write_text("product: globex\n", encoding="utf-8")

    assert books.repo_product(artifacts, "mobile_app") == "acme"
    assert books.repo_product(artifacts, "missing") is None
    assert books.product_repositories(artifacts, "acme") == ["api_service", "mobile_app"]
    assert books.product_repositories(artifacts, "globex") == ["other_app"]


def test_sync_repo_product_writes_binding_from_agents_yml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts = tmp_path / "artifacts"
    (artifacts / "services" / "mobile_app").mkdir(parents=True)
    code = tmp_path / "mobile-app"
    _init_git(code)
    (code / "agents.yml").write_text("book:\n  product: acme\n", encoding="utf-8")

    cfg = tmp_path / "config.toml"
    cfg.write_text(f'config_version = 2\nartifacts_dir = "{artifacts.as_posix()}"\n', encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(cfg))

    bound = books.sync_repo_product(code)
    assert bound == artifacts / "services" / "mobile_app" / "product.yml"
    assert bound is not None and bound.read_text(encoding="utf-8") == "product: acme\n"
    assert books.repo_product(artifacts, "mobile_app") == "acme"


def test_product_home_and_manuals_home_use_active_book_branch_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts = tmp_path / "artifacts"
    _init_git(artifacts)
    (artifacts / ".gitignore").write_text("notes/\n", encoding="utf-8")
    _git(artifacts, "add", ".gitignore")
    _git(artifacts, "commit", "-m", "init")
    wt = tmp_path / "artifacts-wt"
    _git(artifacts, "worktree", "add", "-b", "milestone/0001-fresh", str(wt))

    code = tmp_path / "web-app"
    _init_git(code)
    (code / "agents.yml").write_text("book:\n  product: acme\n", encoding="utf-8")
    _git(code, "add", "agents.yml")
    _git(code, "commit", "-m", "init")
    _git(code, "checkout", "-b", "milestone/0001-fresh")

    cfg = tmp_path / "config.toml"
    cfg.write_text(f'config_version = 2\nartifacts_dir = "{artifacts.as_posix()}"\n', encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(cfg))

    assert books.product_home(code) == wt.resolve() / "products" / "acme"
    assert books.manuals_home(code) == wt.resolve() / "products" / "acme" / "manuals"


def test_repo_product_strips_inline_comments(tmp_path: Path) -> None:
    artifacts = tmp_path / "artifacts"
    for repo, text in (
        ("api_service", "product: acme # shared product\n"),
        ("web_app", 'product: "acme" # quoted comment\n'),
        ("mobile_app", "product: 'globex' # single quoted\n"),
        ("empty_app", "product:   # only comment\n"),
    ):
        folder = artifacts / "services" / repo
        folder.mkdir(parents=True)
        (folder / books.PRODUCT_BINDING_FILE).write_text(text, encoding="utf-8")

    assert books.repo_product(artifacts, "api_service") == "acme"
    assert books.repo_product(artifacts, "web_app") == "acme"
    assert books.repo_product(artifacts, "mobile_app") == "globex"
    assert books.repo_product(artifacts, "empty_app") is None


def test_artifacts_ignored_tracks_epics_and_ignores_gate_context() -> None:
    from stablemate_core import config

    assert "gate-context.md" in config.ARTIFACTS_IGNORED
    assert "epics/" not in config.ARTIFACTS_IGNORED
