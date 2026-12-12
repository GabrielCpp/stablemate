"""Stacked branches: cutting a branch on top of another branch and targeting stacked PRs per repository."""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest
from _workspace import Workspace
from workhorse._vendor.stablemate_core import config

from workhorse_workflows.coder.ship import branch as pr
from workhorse_workflows.coder.ship.branch import open_run_prs
from workhorse_workflows.coder.run_branch import branch as branches, base_branch as stacking

Git = Callable[..., subprocess.CompletedProcess]


def _commit_on(git: Git, root: Path, branch: str, filename: str, *, create: bool) -> str:
    git(root, "checkout", "-q", *(["-b"] if create else []), branch)
    (root / filename).write_text(filename + "\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", f"add {filename}")
    return git(root, "rev-parse", "HEAD").stdout.strip()


def test_branch_code_repos_opens_the_run_branch_in_every_workspace_repo(
    workspace: Workspace, logger: logging.Logger, git: Git
) -> None:
    api_parent_sha = _commit_on(git, workspace.api, "feat/parent-api", "parent_api.py", create=True)
    web_parent_sha = _commit_on(git, workspace.web, "feat/parent-web", "parent_web.ts", create=True)

    outcome = branches.branch_code_repos(
        logger, branch="ACME-3", repo_dir=str(workspace.api), workspace="acme"
    )

    assert outcome.branched == ["api", "web"]
    assert git(config.checkout_on(workspace.web, "ACME-3"), "rev-parse", "HEAD").stdout.strip() == web_parent_sha
    assert git(config.checkout_on(workspace.api, "ACME-3"), "rev-parse", "HEAD").stdout.strip() == api_parent_sha
    assert git(workspace.web, "branch", "--show-current").stdout.strip() == "feat/parent-web"
    assert git(workspace.api, "branch", "--show-current").stdout.strip() == "feat/parent-api"


def test_branch_code_repos_falls_back_to_trunk_where_no_pr_carries_the_parent(
    workspace: Workspace,
    logger: logging.Logger,
    git: Git,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api_parent_sha = _commit_on(git, workspace.api, "feat/parent", "parent_api.py", create=True)
    pr = SimpleNamespace(head=SimpleNamespace(sha=api_parent_sha))
    monkeypatch.setattr(
        stacking,
        "open_pr_of",
        lambda folder, branch: pr if folder.name == workspace.api.name else None,
    )
    git(workspace.api, "checkout", "-q", "main")
    web_main_sha = git(workspace.web, "rev-parse", "main").stdout.strip()

    outcome = branches.branch_code_repos(
        logger,
        branch="feat/child",
        repo_dir=str(workspace.api),
        workspace="acme",
        base_branch="feat/parent",
    )

    assert outcome.branched == ["api", "web"]
    api_tree = config.checkout_on(workspace.api, "feat/child")
    web_tree = config.checkout_on(workspace.web, "feat/child")
    assert api_tree != workspace.api
    assert web_tree != workspace.web
    assert git(api_tree, "rev-parse", "HEAD").stdout.strip() == api_parent_sha
    assert git(web_tree, "rev-parse", "HEAD").stdout.strip() == web_main_sha
    assert git(workspace.api, "branch", "--show-current").stdout.strip() == "main"
    assert git(workspace.web, "branch", "--show-current").stdout.strip() == "main"


def test_an_epic_opens_one_pr_per_repo_from_the_epic_branch(
    workspace: Workspace, tmp_path: Path, logger: logging.Logger, git: Git, monkeypatch: pytest.MonkeyPatch
) -> None:
    for repo, name in ((workspace.api, "api.git"), (workspace.web, "web.git")):
        bare = tmp_path / name
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        git(repo, "remote", "add", "origin", str(bare))
    _commit_on(git, workspace.api, "epic/ACME-1", "api.py", create=True)
    _commit_on(git, workspace.web, "epic/ACME-1", "web.ts", create=True)
    for repo in (workspace.api, workspace.web):
        git(repo, "checkout", "-q", "main")

    recorded: list[tuple[str, str, str, str, str]] = []

    def record_pr(_logger, path, branch_name, base_name, title, body, _token):
        recorded.append((Path(path).name, branch_name, base_name, title, body))
        return "opened", f"https://example.com/{Path(path).name}/pull/1"

    monkeypatch.setattr(pr, "_push_and_pr", record_pr)
    monkeypatch.setattr(pr, "resolve_github_token", lambda _path: "token")

    out = open_run_prs(
        logger, "epic/ACME-1", "main", repo_dir=str(workspace.api), workspace="acme"
    )

    assert out.status == "opened"
    by_repo = {name: (head_b, base_b, title, body) for name, head_b, base_b, title, body in recorded}
    assert by_repo[workspace.api.name][:2] == ("epic/ACME-1", "main")
    assert by_repo[workspace.web.name][:2] == ("epic/ACME-1", "main")
    assert all("Stacked on" not in body for _, _, _, body in by_repo.values())
    assert by_repo[workspace.api.name][2] == "feat(api): epic/ACME-1"
    assert all(body == pr.PR_BODY for _, _, _, body in by_repo.values())
    assert sorted(out.repo_dirs) == sorted([str(workspace.api), str(workspace.web)])
    assert len(out.pr_urls) == len(out.repo_dirs)


def test_a_repo_with_no_commit_past_its_base_opens_no_pull_request(
    workspace: Workspace, tmp_path: Path, logger: logging.Logger, git: Git, monkeypatch: pytest.MonkeyPatch
) -> None:
    for repo, name in ((workspace.api, "api.git"), (workspace.web, "web.git")):
        bare = tmp_path / name
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        git(repo, "remote", "add", "origin", str(bare))
    branches.branch_code_repos(logger, branch="epic/ACME-1", repo_dir=str(workspace.api), workspace="acme")
    _commit_on(git, config.checkout_on(workspace.api, "epic/ACME-1"), "epic/ACME-1", "api.py", create=False)

    recorded: list[str] = []

    def record_pr(_logger, path, _branch, _base, _title, _body, _token):
        recorded.append(Path(path).name)
        return "opened", f"https://example.com/{Path(path).name}/pull/1"

    monkeypatch.setattr(pr, "_push_and_pr", record_pr)
    monkeypatch.setattr(pr, "resolve_github_token", lambda _path: "token")

    out = open_run_prs(logger, "epic/ACME-1", "main", repo_dir=str(workspace.api), workspace="acme")

    assert out.status == "opened"
    assert recorded == [workspace.api.name]
