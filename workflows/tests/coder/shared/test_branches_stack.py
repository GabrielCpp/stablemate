"""Stacked branches: cutting a branch on top of another branch and targeting stacked PRs per repository."""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from _workspace import Workspace
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder.main.nodes import pr
from workhorse_workflows.coder.main.nodes.pr import open_run_prs
from workhorse_workflows.coder.shared import branches

Git = Callable[..., subprocess.CompletedProcess]


@pytest.fixture
def worktrees(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "worktrees"
    path = tmp_path / "home-config.toml"
    existing = path.read_text(encoding="utf-8") if path.is_file() else ""
    path.write_text(f'worktree_dir = "{folder}"\n' + existing, encoding="utf-8")
    monkeypatch.setenv("STABLEMATE_CONFIG", str(path))
    return folder


def _lone(tmp_path: Path, git: Git) -> Path:
    root = tmp_path / "lone"
    root.mkdir()
    (root / "agents.yml").write_text("repo:\n  id_prefix: X\nbook:\n  home: repo\n", encoding="utf-8")
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "Initial commit")
    return root


def _commit_on(git: Git, root: Path, branch: str, filename: str, *, create: bool) -> str:
    git(root, "checkout", "-q", *(["-b"] if create else []), branch)
    (root / filename).write_text(filename + "\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", f"add {filename}")
    return git(root, "rev-parse", "HEAD").stdout.strip()


def test_cut_run_branch_stacks_lone_repo_on_requested_base_branch(
    tmp_path: Path, worktrees: Path, logger: logging.Logger, git: Git
) -> None:
    lone = _lone(tmp_path, git)
    parent_sha = _commit_on(git, lone, "feat/parent", "parent.py", create=True)
    git(lone, "checkout", "-q", "main")

    cut = branches.cut_run_branch(
        logger, "child", repo_dir=str(lone), base_branch="feat/parent"
    )

    assert cut.branch == "feat/child"
    assert cut.base_branch == "feat/parent"
    assert git(lone, "branch", "--show-current").stdout.strip() == "feat/child"
    assert git(lone, "rev-parse", "HEAD").stdout.strip() == parent_sha
    assert (lone / "parent.py").is_file()


def test_cut_run_branch_refuses_unknown_base_branch(
    tmp_path: Path, worktrees: Path, logger: logging.Logger, git: Git
) -> None:
    lone = _lone(tmp_path, git)

    with pytest.raises(WorkflowFailed, match="feat/missing"):
        branches.cut_run_branch(
            logger, "child", repo_dir=str(lone), base_branch="feat/missing"
        )


def test_cut_run_branch_leaves_workspace_code_repos_unbranched_until_planning(
    workspace: Workspace, logger: logging.Logger, git: Git
) -> None:
    _commit_on(git, workspace.api, "feat/parent", "parent_api.py", create=True)
    git(workspace.api, "checkout", "-q", "main")

    cut = branches.cut_run_branch(
        logger,
        "child",
        repo_dir=str(workspace.api),
        workspace="acme",
        base_branch="feat/parent",
    )

    assert cut.branch == "feat/child"
    assert cut.base_branch == "feat/parent"
    assert git(workspace.api, "branch", "--show-current").stdout.strip() == "main"
    assert git(workspace.web, "branch", "--show-current").stdout.strip() == "main"
    assert git(workspace.api, "branch", "--list", "feat/child").stdout.strip() == ""
    assert git(workspace.web, "branch", "--list", "feat/child").stdout.strip() == ""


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
    assert git(workspace.web, "branch", "--show-current").stdout.strip() == "ACME-3"
    assert git(workspace.web, "rev-parse", "HEAD").stdout.strip() == web_parent_sha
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
    assert git(workspace.api, "branch", "--show-current").stdout.strip() == "feat/child"
    assert git(workspace.api, "rev-parse", "HEAD").stdout.strip() == api_parent_sha
    assert git(workspace.web, "branch", "--show-current").stdout.strip() == "feat/child"
    assert git(workspace.web, "rev-parse", "HEAD").stdout.strip() == web_main_sha


def test_open_run_prs_targets_stacked_base_where_present_and_trunk_elsewhere(
    workspace: Workspace, tmp_path: Path, logger: logging.Logger, git: Git, monkeypatch: pytest.MonkeyPatch
) -> None:
    for repo, name in ((workspace.api, "api.git"), (workspace.web, "web.git")):
        bare = tmp_path / name
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        git(repo, "remote", "add", "origin", str(bare))

    _commit_on(git, workspace.api, "feat/parent", "parent_api.py", create=True)
    git(workspace.api, "checkout", "-q", "main")

    branches.cut_run_branch(
        logger,
        "child",
        repo_dir=str(workspace.api),
        workspace="acme",
        base_branch="feat/parent",
    )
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
    _commit_on(git, workspace.api, "feat/child", "child_api.py", create=False)
    _commit_on(git, workspace.web, "feat/child", "child_web.ts", create=False)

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
