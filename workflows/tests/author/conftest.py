"""Shared fixtures for the author tests."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from _fakes import StubRunner
from workhorse._vendor.stablemate_core import config as core_config
from workhorse.artifacts import ArtifactWriter
from workhorse.config_run import RunConfig
from workhorse.pyflow import Workflow
from workhorse.pyflow.driver import Resume, drive
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows import author
from workhorse_workflows.kit import commit_checks


@pytest.fixture(autouse=True)
def _no_commit_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip the cold `farrier` checks a commit would run."""
    monkeypatch.setattr(commit_checks, "failing_checks", lambda *args: [])


@pytest.fixture
def repo(repo: Path, git: Callable[..., subprocess.CompletedProcess]) -> Path:
    """The consuming repo, with a git artifacts folder."""
    artifacts = core_config.ensure_artifacts_repo()
    git(artifacts, "commit", "-q", "--allow-empty", "-m", "init")
    return repo


@pytest.fixture
def write() -> Callable[[Path, str], Path]:
    """Write text to a path, creating parents."""

    def _write(path: Path, text: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    return _write


@pytest.fixture
def env(tmp_path: Path) -> Callable[..., RunEnv]:
    """A `RunEnv` for a fresh run, or a resumed one when handed a run directory."""

    def _env(*, run_dir: Path | None = None, name: str = "author") -> RunEnv:
        writer = (
            ArtifactWriter.resume(run_dir)
            if run_dir is not None
            else ArtifactWriter(name, tmp_path / "runs", run_id="t")
        )
        return RunEnv(
            writer=writer,
            workflow_dir=Path(author.__file__).parent,
            session_id_path=writer.run_dir / ".session_id",
            config=RunConfig(),
        )

    return _env


@pytest.fixture
def drive_flow() -> Callable[..., Any]:
    """`drive`, with the scripted agent handed to the run."""

    def _drive(flow: Workflow, run_env: RunEnv, agent: Any, resume: Resume | None = None) -> Any:
        return drive(flow, replace(run_env, agent_runner=StubRunner(agent)), resume)

    return _drive
