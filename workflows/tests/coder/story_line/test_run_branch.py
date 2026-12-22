"""The run branch the owner opens in every repo of the workspace before any lane works."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.coder.story_line import Coder
from coder.story_line.stubs import _Agent, _Sub, _on

Git = Callable[..., subprocess.CompletedProcess]


def test_a_second_workspace_repo_is_on_the_run_branch_before_dev_starts(
    second_repo: Path,
    epic: Callable[..., Path],
    workspace: Path,
    name_workspace: Callable[[dict[str, Path]], None],
    write: Callable[[Path, str], Path],
    git: Git,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dev branches nothing, so the owner puts each repo the plan may name on the run branch when it opens the story."""
    repo = epic()
    web = second_repo
    name_workspace({"api": workspace / "api", "web": web})
    git(web, "checkout", "-q", "-b", "feat/base")
    write(web / "base.txt", "base\n")
    git(web, "add", "-A")
    git(web, "commit", "-qm", "the base the checkout holds")
    base_sha = git(web, "rev-parse", "HEAD").stdout.strip()
    sub = _Sub(repo).install(monkeypatch)

    drive_flow(Coder(mode="story", story="STORY-1"), env(), _Agent())

    assert sub.calls_to("Dev"), sub.calls
    tree = _on(web, "story/ID-STORY-1")
    assert tree != web
    assert git(tree, "rev-parse", "HEAD").stdout.strip() == base_sha
    assert git(web, "branch", "--show-current").stdout.strip() == "feat/base"
