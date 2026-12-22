"""Shared parts of the stacked launch tests: the open pull requests GitHub would report and the helpers that open a branch."""

from __future__ import annotations

import logging
import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from _milestones import write_launch_milestone
from _workspace import Workspace

from workhorse_workflows.coder.run_branch import branch as branches
from workhorse_workflows.coder.launch.rule import check_launch

Git = Callable[..., subprocess.CompletedProcess]

PARENT = "story/P"
CHILD = "milestone/MS-0001"


class Hub:
    """The open pull requests GitHub would report, by repository folder name and head branch."""

    def __init__(self) -> None:
        self.prs: dict[tuple[str, str], SimpleNamespace] = {}
        self.edits: list[tuple[str, str]] = []
        self.bodies: list[str] = []

    def open(self, repo: Path, branch: str, sha: str, base: str = "main") -> SimpleNamespace:
        found = SimpleNamespace(
            head=SimpleNamespace(sha=sha),
            base=SimpleNamespace(ref=base),
            html_url=f"https://example.com/{repo.name}/{branch}",
            body="",
        )

        def edit(*, base: str = "", body: str = "") -> None:
            if base:
                self.edits.append((branch, base))
            if body:
                self.bodies.append(body)
                found.body = body

        found.edit = edit
        self.prs[(repo.name, branch)] = found
        return found

    def close(self, repo: Path, branch: str) -> None:
        del self.prs[(repo.name, branch)]




def _commit(git: Git, where: Path, name: str, text: str = "x\n") -> str:
    (where / name).write_text(text, encoding="utf-8")
    git(where, "add", name)
    git(where, "commit", "-qm", f"add {name}")
    return git(where, "rev-parse", "HEAD").stdout.strip()


def _sha(git: Git, repo: Path, ref: str) -> str:
    return git(repo, "rev-parse", ref).stdout.strip()


def _parent(git: Git, repo: Path, hub: Hub) -> tuple[str, str]:
    """A pushed parent branch with an open PR, then a commit past that head the PR does not hold."""
    git(repo, "checkout", "-q", "-b", PARENT)
    pushed = _commit(git, repo, "parent.py")
    git(repo, "push", "-q", "origin", PARENT)
    unpushed = _commit(git, repo, "local-only.py")
    git(repo, "checkout", "-q", "main")
    hub.open(repo, PARENT, pushed)
    return pushed, unpushed


def _open(logger: logging.Logger, stack: Workspace, base: str = "", run_dir: str = "run") -> Any:
    return branches.open_story(
        logger,
        "",
        repo_dir=str(stack.api),
        workspace="acme",
        branch=CHILD,
        base_branch=base,
        run_dir=run_dir,
    )


def _launch(stack: Workspace, base: str = "", run_dir: str = "") -> Any:
    write_launch_milestone(stack.api, "EPIC-1")
    return check_launch(
        logging.getLogger("test.launch"),
        base_branch=base,
        run_dir=run_dir,
        repo_dir=str(stack.api),
        workspace="acme",
    )


def _beat(run_dir: Path, *, pid: int, age: float, terminal: str | None = None) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "run.json").write_text(
        '{"pid": %d, "terminal": %s}' % (pid, f'"{terminal}"' if terminal else "null"),
        encoding="utf-8",
    )
    checkpoint = run_dir / "checkpoint.json"
    checkpoint.write_text("{}", encoding="utf-8")
    stamp = time.time() - age
    os.utime(checkpoint, (stamp, stamp))

