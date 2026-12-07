"""A real workspace with a branch to review, and a driver that gives the run a CLI name."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from _fakes import StubRunner
from workhorse._vendor.stablemate_core import config as core_config
from workhorse.pyflow import Workflow
from workhorse.pyflow.driver import Resume, drive
from workhorse.pyflow.engine import RunEnv

from coder.minted import minted_story
from coder.review.scripted import NamedBackend


@pytest.fixture
def workspace(
    code_repos: dict[str, Path],
    git: Callable[..., subprocess.CompletedProcess],
    write: Callable[[Path, str], Path],
    monkeypatch: pytest.MonkeyPatch,
    name_workspace: Callable[[dict[str, Path]], None],
) -> dict[str, Path]:
    """`api` holds a commit past `main`. `web` holds nothing past it."""
    repos = code_repos
    git(repos["api"], "switch", "-q", "-c", "topic")
    write(repos["api"] / "main.go", "package main\n")
    git(repos["api"], "add", "-A")
    git(repos["api"], "commit", "-qm", "feat(api): add main")
    name_workspace(repos)
    monkeypatch.chdir(repos["api"])
    return repos


@pytest.fixture
def drive_as(ambient: dict[str, str]) -> Callable[..., Any]:
    """`drive`, with the scripted agent handed to the run and the run's CLI named."""

    def _drive(
        flow: Workflow, run_env: RunEnv, agent: Any, cli: str = "codex", resume: Resume | None = None
    ) -> Any:
        for field, value in ambient.items():
            if field in type(flow).model_fields and not getattr(flow, field):
                setattr(flow, field, value)
        if "depth" in type(flow).model_fields and "depth" not in flow.model_fields_set:
            flow.depth = "medium"
        runner = StubRunner(agent, backend=NamedBackend(cli))
        return drive(flow, replace(run_env, agent_runner=runner), resume)

    return _drive


@pytest.fixture
def story(workspace: dict[str, Path]) -> str:
    """A story authored in the artifacts repo, and its id."""
    return minted_story(core_config.ensure_artifacts_repo(), workspace["api"])
