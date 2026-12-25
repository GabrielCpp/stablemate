"""A real workspace with a branch to review, a story in its book, and the operator's stand-in."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from workhorse._vendor.stablemate_core import config as core_config

from coder.minted import minted_story
from coder.qa.conftest import resolve

__all__ = ["resolve"]


@pytest.fixture
def topic_repos(
    code_repos: dict[str, Path],
    git: Callable[..., subprocess.CompletedProcess[str]],
    name_workspace: Callable[[dict[str, Path]], None],
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Path]:
    """`api` is on a branch that starts at `main`. `web` holds nothing past it."""
    git(code_repos["api"], "switch", "-q", "-c", "topic")
    name_workspace(code_repos)
    monkeypatch.chdir(code_repos["api"])
    return code_repos


@pytest.fixture
def story(topic_repos: dict[str, Path]) -> str:
    """A story authored in the artifacts repo, and its id."""
    return minted_story(core_config.ensure_artifacts_repo(), topic_repos["api"])
