from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from _fix_ci import lay_repos

from workhorse_workflows.kit import credentials


@pytest.fixture(autouse=True)
def no_gh_login(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(credentials, "gh_login_token", lambda: "")


@pytest.fixture(autouse=True)
def ambient_token_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    """A GitHub token in the developer's own shell, which the run must never pick up."""
    monkeypatch.setenv("GH_TOKEN", "ambient-token")
    monkeypatch.setenv("GITHUB_TOKEN", "ambient-token")


@pytest.fixture
def repos(
    tmp_path: Path,
    repo: Path,
    git: Callable[..., subprocess.CompletedProcess],
    name_workspace: Callable[[dict[str, Path]], None],
) -> dict[str, Path]:
    return lay_repos(tmp_path, repo, git, name_workspace)
