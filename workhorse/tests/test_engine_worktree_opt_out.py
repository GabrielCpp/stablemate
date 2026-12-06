"""Workflows that manage their own worktrees refuse engine --worktree dispatch and supply active_repo_dir()."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

from workhorse.pyflow import Done, Registry, Transition, Workflow
from workhorse.pyflow import run as run_mod
from workhorse.pyflow.run import RunInvocation, run_pyflow

HAVE_GIT = shutil.which("git") is not None


class _SelfManaged(Workflow):
    ENGINE_WORKTREE = False

    def start(self) -> Transition:
        return Done(None)


class _DynamicRepoDir(Workflow):
    def active_repo_dir(self) -> str:
        return "/tmp/active-story-worktree"

    def start(self) -> Transition:
        return Done(None)


def _init_repo(repo: Path) -> None:
    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
            cwd=repo,
            check=True,
            capture_output=True,
        )

    git("init", "-b", "main")
    (repo / "README.md").write_text("hi\n", encoding="utf-8")
    git("add", "README.md")
    git("commit", "-m", "initial")


def test_engine_worktree_false_refuses_worktree_flag_without_cutting_one(capsys: Any) -> None:
    if not HAVE_GIT:
        return
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "acme"
        worktree_dir = Path(tmp) / "worktrees"
        runs_dir = Path(tmp) / "runs"
        repo.mkdir()
        worktree_dir.mkdir()
        _init_repo(repo)
        registry = Registry("self-managed", package="workhorse")
        registry.add_flows(main=_SelfManaged)
        registry.entry = _SelfManaged

        with patch.object(run_mod, "resolve_worktree_dir", lambda: worktree_dir):
            code = run_pyflow(
                RunInvocation(
                    registry=registry,
                    runs_dir=runs_dir,
                    flow="main",
                    run_id="t",
                    params={"repo_dir": str(repo)},
                    worktree=True,
                )
            )
            dry_code = run_pyflow(
                RunInvocation(
                    registry=registry,
                    runs_dir=runs_dir,
                    flow="main",
                    run_id="t-dry",
                    params={"repo_dir": str(repo)},
                    worktree=True,
                    dry_run=True,
                )
            )
            ok_code = run_pyflow(
                RunInvocation(
                    registry=registry,
                    runs_dir=runs_dir,
                    flow="main",
                    run_id="t-ok",
                    params={"repo_dir": str(repo)},
                    worktree=False,
                )
            )

        assert code == 1
        assert dry_code == 1
        assert ok_code == 0
        assert "refuses --worktree" in capsys.readouterr().out
        assert list(worktree_dir.iterdir()) == []


def test_active_repo_dir_controls_fill_and_agent_cwd() -> None:
    captured: list[dict[str, Any]] = []

    class _CaptureEngine:
        def __init__(self, run_dir: Path) -> None:
            self.run_dir = run_dir
            self.worktree_dispatched = False

        def agent(self, prompt: str, **options: Any) -> dict[str, Any]:
            captured.append(options)
            return {}

    def _node(logger: Any, repo_dir: str = "") -> str:
        return repo_dir

    with tempfile.TemporaryDirectory() as tmp:
        wf = _DynamicRepoDir(repo_dir="/tmp/launch-dir")
        wf._engine = _CaptureEngine(Path(tmp))  # pyright: ignore[reportPrivateUsage]
        filled = wf._fill(_node, (), {}, skip=1)  # pyright: ignore[reportPrivateUsage]
        wf.agent("prompts/x.md", returns=dict)

        assert filled == {"repo_dir": "/tmp/active-story-worktree"}
        assert captured[0]["cwd"] == "/tmp/active-story-worktree"
