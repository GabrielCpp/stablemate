"""Suite-wide fixtures for the workflows tests."""

from __future__ import annotations

import logging
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

pytest_plugins = ["private_tmp"]


@pytest.fixture(autouse=True)
def _artifacts_dir_is_per_test(tmp_path_factory, monkeypatch):
    """Specs live in the user's artifacts folder, so no test may resolve to the real one."""
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(tmp_path_factory.mktemp("artifacts")))


TOOL_CACHE = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")


@pytest.fixture(autouse=True)
def _no_real_home(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", TOOL_CACHE)
    monkeypatch.setenv("STABLEMATE_CACHE_DIR", str(tmp_path_factory.mktemp("stablemate-cache")))
    monkeypatch.setenv("HOME", str(tmp_path_factory.mktemp("home")))


@pytest.fixture
def logger(request: pytest.FixtureRequest) -> logging.Logger:
    """The `logger` every node takes first."""
    return logging.getLogger(f"test.{request.path.parent.name}")


@pytest.fixture
def git() -> Callable[..., subprocess.CompletedProcess]:
    """`git` in a directory, checked."""

    def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)

    return _git


@pytest.fixture(autouse=True)
def _git_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    """An author for every commit, including the ones a node makes in a repo it created."""
    for key, value in (
        ("GIT_AUTHOR_NAME", "Test"),
        ("GIT_AUTHOR_EMAIL", "test@example.com"),
        ("GIT_COMMITTER_NAME", "Test"),
        ("GIT_COMMITTER_EMAIL", "test@example.com"),
    ):
        monkeypatch.setenv(key, value)


@pytest.fixture
def repo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    git: Callable[..., subprocess.CompletedProcess],
) -> Path:
    """A real git repo with one commit, pinned as the consuming repo for the test."""
    root = tmp_path / "acme"
    root.mkdir()
    (root / "agents.yml").write_text("repo:\n  id_prefix: X\nbook:\n  home: repo\n", encoding="utf-8")
    git(root, "init", "-q", "-b", "main")
    (root / "README.md").write_text("# acme\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "Initial commit")
    monkeypatch.chdir(root)
    return root
