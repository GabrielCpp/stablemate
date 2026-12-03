"""Stacked branches: cutting a branch on top of another branch and targeting stacked PRs per repository."""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from _workspace import Workspace
from workhorse._vendor.stablemate_core import config

from workhorse_workflows.coder.main.nodes import pr
from workhorse_workflows.coder.main.nodes.pr import open_run_prs
from workhorse_workflows.coder.shared import branches

Git = Callable[..., subprocess.CompletedProcess]


def _commit_on(git: Git, root: Path, branch: str, filename: str, *, create: bool) -> str:
    git(root, "checkout", "-q", *(["-b"] if create else []), branch)
    (root / filename).write_text(filename + "\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", f"add {filename}")
    return git(root, "rev-parse", "HEAD").stdout.strip()


def test_branch_code_repos_stacks_only_planned_repos_and_skips_untouched_ones(
    workspace: Workspace, logger: logging.Logger, git: Git
) -> None:
    api_parent_sha = _commit_on(git, workspace.api, "feat/parent-api", "parent_api.py", create=True)
    web_parent_sha = _commit_on(git, workspace.web, "feat/parent-web", "parent_web.ts", create=True)

    outcome = branches.branch_code_repos(
        logger,
        branch="ACME-3",
        repo_dir=str(workspace.api),
        workspace="acme",
        plan={"services": [{"repo": "web", "path": ".", "type": "ts", "plan_file": "plan.md"}]},
    )

    assert outcome.branched == ["web"]
    tree = config.checkout_on(workspace.web, "ACME-3")
    assert tree != workspace.web
    assert git(tree, "rev-parse", "HEAD").stdout.strip() == web_parent_sha
    assert git(workspace.web, "branch", "--show-current").stdout.strip() == "feat/parent-web"
    assert git(workspace.api, "branch", "--show-current").stdout.strip() == "feat/parent-api"
    assert git(workspace.api, "branch", "--list", "ACME-3").stdout.strip() == ""
    assert api_parent_sha != web_parent_sha


def test_branch_code_repos_includes_shared_packages_and_falls_back_to_trunk(
    workspace: Workspace, logger: logging.Logger, git: Git
) -> None:
    api_parent_sha = _commit_on(git, workspace.api, "feat/parent", "parent_api.py", create=True)
    git(workspace.api, "checkout", "-q", "main")
    web_main_sha = git(workspace.web, "rev-parse", "main").stdout.strip()

    outcome = branches.branch_code_repos(
        logger,
        branch="feat/child",
        repo_dir=str(workspace.api),
        workspace="acme",
        plan={
            "services": [{"repo": "api", "path": ".", "type": "go", "plan_file": "plan.md"}],
            "shared_packages": [{"repo": "web", "path": ".", "type": "ts", "plan_file": "plan.md"}],
        },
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


def test_open_run_prs_targets_stacked_base_where_present_and_trunk_elsewhere(
    workspace: Workspace, tmp_path: Path, logger: logging.Logger, git: Git, monkeypatch: pytest.MonkeyPatch
) -> None:
    for repo, name in ((workspace.api, "api.git"), (workspace.web, "web.git")):
        bare = tmp_path / name
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        git(repo, "remote", "add", "origin", str(bare))

    _commit_on(git, workspace.api, "feat/parent", "parent_api.py", create=True)
    git(workspace.api, "checkout", "-q", "main")

    branches.branch_code_repos(
        logger,
        branch="feat/child",
        repo_dir=str(workspace.api),
        workspace="acme",
        plan={
            "services": [
                {"repo": "api", "path": ".", "type": "go", "plan_file": "plan.md"},
                {"repo": "web", "path": ".", "type": "ts", "plan_file": "plan.md"},
            ]
        },
        base_branch="feat/parent",
    )
    for repo, filename in ((workspace.api, "child_api.py"), (workspace.web, "child_web.ts")):
        tree = config.checkout_on(repo, "feat/child")
        (tree / filename).write_text(filename + "\n", encoding="utf-8")
        git(tree, "add", "-A")
        git(tree, "commit", "-qm", f"add {filename}")

    recorded: list[tuple[str, str, str, str]] = []

    def record_pr(_logger, path, branch_name, base_name, _title, body, _token):
        recorded.append((Path(path).name, branch_name, base_name, body))
        return "opened", f"https://example.com/{Path(path).name}/pull/1"

    monkeypatch.setattr(pr, "_push_and_pr", record_pr)
    monkeypatch.setattr(pr, "resolve_github_token", lambda _path: "token")

    out = open_run_prs(
        logger,
        "feat/child",
        "feat/parent",
        stories=["acme-2"],
        repo_dir=str(workspace.api),
        workspace="acme",
        stack_base="feat/parent",
    )

    assert out.status == "opened"
    by_repo = {name: (head_b, base_b, body) for name, head_b, base_b, body in recorded}
    assert by_repo[workspace.api.name][:2] == ("feat/child", "feat/parent")
    assert "Stacked on `feat/parent`" in by_repo[workspace.api.name][2]
    assert by_repo[workspace.web.name][:2] == ("feat/child", "main")
    assert "Stacked on" not in by_repo[workspace.web.name][2]
