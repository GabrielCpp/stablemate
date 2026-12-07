"""A workspace with a bare origin per repository, and the settle package's GitHub replaced by one that follows them."""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path

import pytest
from _settled import Github, install
from _stacked import SERVICES, Git, _commit
from _workspace import Workspace
from workhorse._vendor.stablemate_core import config as core_config

from workhorse_workflows.coder.settle.sweep import sweep
from workhorse_workflows.coder.shared import branches, delivery
from workhorse_workflows.coder.shared.branches import book_worktree
from workhorse_workflows.coder.shared.schemas.settle import SweepResult
from workhorse_workflows.kit.worktrees import worktree_path


class World:
    """The workspace, its pull requests and the moves an operator and a coworker make in it."""

    def __init__(self, stack: Workspace, git: Git, logger: logging.Logger, github: Github) -> None:
        self.stack = stack
        self.git = git
        self.logger = logger
        self.github = github
        self.repos = {"api": stack.api, "web": stack.web}

    def cut(self, branch: str, base: str = "", run: str = "run-1") -> dict[str, Path]:
        opened = branches.open_story(
            self.logger, "", repo_dir=str(self.stack.api), workspace="acme", branch=branch, base_branch=base, run_dir=run
        )
        branches.branch_code_repos(
            self.logger,
            branch=branch,
            repo_dir=str(self.stack.api),
            workspace="acme",
            plan=SERVICES,
            base_branch=base,
        )
        return {"api": Path(opened.worktree), "web": worktree_path(self.stack.web, branch)}

    def ship(self, branch: str, base: str = "main", run: str = "run-1") -> dict[str, Path]:
        trees = self.cut(branch, base if base != "main" else "", run)
        stem = branch.replace("/", "-")
        for name, tree in trees.items():
            _commit(self.git, tree, f"{stem}-{name}.py")
            self.git(tree, "push", "-q", "origin", branch)
            self.github.open(self.repos[name], branch, base)
        book = book_worktree(branch)
        assert book is not None
        _commit(self.git, book, f"{stem}-book.md")
        return trees

    def sync(self, branch: str) -> None:
        for name, repo in self.repos.items():
            found = self.github.prs.get((repo.name, branch))
            if found is not None and found.state == "open":
                found.head.sha = self.github.origin_tip(repo, branch)

    def trunk_moves(self, name: str, text: str = "main\n") -> str:
        repo = self.stack.api
        sha = _commit(self.git, repo, name, text)
        self.git(repo, "push", "-q", "origin", "main")
        web = self.stack.web
        _commit(self.git, web, name, text)
        self.git(web, "push", "-q", "origin", "main")
        return sha

    def merged(self, branch: str) -> None:
        for repo in self.repos.values():
            self.github.merge(repo, branch)

    def sweep(self, launch: bool = False, own: tuple[str, ...] = (), raw: bool = False) -> SweepResult:
        found = sweep(self.logger, str(self.stack.api), "acme", launch, list(own), [])
        if not raw:
            found.lines = {key: line.partition(", book older than code")[0] for key, line in found.lines.items()}
        return found

    def ci_came_back(self, found: SweepResult) -> None:
        for target in found.pushed:
            delivery.set_flag(self.repos[target.repo], target.branch, delivery.CI, "")

    @property
    def top(self) -> Path:
        found = core_config.artifacts_toplevel()
        assert found is not None
        return found

    def book(self, branch: str) -> Path:
        found = book_worktree(branch)
        assert found is not None
        return found

    def tip(self, repo: str, ref: str) -> str:
        return self.git(self.repos[repo], "rev-parse", ref).stdout.strip()


@pytest.fixture
def github(git: Git, monkeypatch: pytest.MonkeyPatch) -> Github:
    found = Github(git)
    install(monkeypatch, found)
    return found


@pytest.fixture
def world(stack: Workspace, git: Git, tmp_path: Path, logger: logging.Logger, github: Github) -> World:
    top = core_config.artifacts_toplevel()
    assert top is not None
    bare = tmp_path / "artifacts.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    git(top, "remote", "add", "origin", str(bare))
    git(top, "push", "-q", "origin", git(top, "symbolic-ref", "--short", "HEAD").stdout.strip())
    return World(stack, git, logger, github)

