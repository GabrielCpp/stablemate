"""Post-planning lazy branching in `Dev` and `Coder`."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from _epics import epics_root
from coder.dev.fake_agent import FakeAgent
from coder.dev.story import EPIC, STORY, STORY_MD
from workhorse._vendor.stablemate_core import config as core_config
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.coder.dev.flow import Dev
from workhorse_workflows.coder.shared.schemas.dev_story import DevOutcome

Git = Callable[..., subprocess.CompletedProcess]


class _SingleRepoPlanAgent(FakeAgent):
    """A dev agent whose plan phase names only `api`, and records branches seen at build start."""

    def __init__(self, workspace: dict[str, Path], git: Git) -> None:
        super().__init__(workspace, repo="api")
        self._git = git
        self.build_start_branches: dict[str, str] = {}
        self.build_start_heads: dict[str, str] = {}

    def _dev_plan(self, data: dict[str, Any], nth: int) -> dict[str, Any]:
        base = super()._dev_plan(data, nth)
        return {
            **base,
            "services": [
                {"repo": "api", "path": ".", "type": "go", "plan_file": "plan-api.md"}
            ],
            "implementation_order": ["api::."],
        }

    def _dev_build(self, data: dict[str, Any], nth: int) -> dict[str, Any]:
        for name, path in self.workspace.items():
            self.build_start_branches[name] = (
                self._git(path, "branch", "--show-current").stdout.strip()
            )
            self.build_start_heads[name] = (
                self._git(path, "rev-parse", "HEAD").stdout.strip()
            )
        return super()._dev_build(data, nth)


def test_dev_plan_branches_only_planned_repo_from_stacked_base_before_build(
    tmp_path: Path,
    docs: Path,
    workspace: dict[str, Path],
    name_workspace: Callable[[dict[str, Path]], None],
    write: Callable[[Path, str], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    git: Git,
) -> None:
    """When `story_services` is empty and the planner selects `api`, only `api` gets branched before build."""
    story_file = epics_root() / EPIC / "stories" / STORY / "story.md"
    story_file.write_text(
        STORY_MD.replace("services: [api, web]\n", ""), encoding="utf-8"
    )

    web = tmp_path / "ws" / "web"
    web.mkdir(parents=True)
    git(web, "init", "-q", "-b", "main")
    write(web / "README.md", "# web\n")
    git(web, "add", "-A")
    git(web, "commit", "-qm", "Initial commit")
    two_repos = {"api": workspace["api"], "web": web}
    name_workspace(two_repos)

    git(two_repos["api"], "checkout", "-q", "-b", "ACME-2")
    (two_repos["api"] / "parent.go").write_text("package links\n", encoding="utf-8")
    git(two_repos["api"], "add", "-A")
    git(two_repos["api"], "commit", "-qm", "parent api commit")
    api_base_sha = git(two_repos["api"], "rev-parse", "HEAD").stdout.strip()

    git(two_repos["web"], "checkout", "-q", "-b", "ACME-1")
    (two_repos["web"] / "parent.js").write_text("export const x = 1;\n", encoding="utf-8")
    git(two_repos["web"], "add", "-A")
    git(two_repos["web"], "commit", "-qm", "parent web commit")

    agent = _SingleRepoPlanAgent(two_repos, git)
    flow = Dev(
        story=STORY,
        epic=EPIC,
        operator_mode="auto",
        branch="ACME-3",
    )

    result = drive_flow(flow, env(), agent)

    assert isinstance(result, DevOutcome)
    assert result.status == "ready"
    assert agent.build_start_branches == {"api": "ACME-2", "web": "ACME-1"}
    story_tree = core_config.checkout_on(two_repos["api"], "ACME-3")
    assert story_tree != two_repos["api"]
    assert git(story_tree, "rev-parse", "HEAD").stdout.strip() == api_base_sha
    assert git(two_repos["api"], "branch", "--show-current").stdout.strip() == "ACME-2"
    assert git(two_repos["web"], "branch", "--show-current").stdout.strip() == "ACME-1"
    assert git(two_repos["web"], "branch", "--list", "ACME-3").stdout.strip() == ""


def test_coder_commit_delivery_forwards_explicit_branch() -> None:
    """`Coder(delivery='commit')` keeps `branch=''` by default and forwards an explicit `branch`."""
    from workhorse_workflows.coder.main.flow import Coder

    default_coder = Coder(delivery="commit")
    assert default_coder._branch() == ""

    lazy_coder = Coder(delivery="commit", branch="ACME-3")
    assert lazy_coder._branch() == "ACME-3"

