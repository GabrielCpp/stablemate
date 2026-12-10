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

from coder.dev.story import make_dev

Git = Callable[..., subprocess.CompletedProcess]


class _SingleRepoPlanAgent(FakeAgent):
    """A dev agent that records each repo's branch and head when its implement turn starts."""

    def __init__(self, workspace: dict[str, Path], git: Git) -> None:
        super().__init__(workspace, repo="api")
        self._git = git
        self.build_start_branches: dict[str, str] = {}
        self.build_start_heads: dict[str, str] = {}

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        if Path(node.prompt).stem == "dev-implement":
            for name, path in self.workspace.items():
                self.build_start_branches[name] = self._git(path, "branch", "--show-current").stdout.strip()
                self.build_start_heads[name] = self._git(path, "rev-parse", "HEAD").stdout.strip()
        text, data = super().__call__(node, ctx, *args, **kwargs)
        if Path(node.prompt).stem == "dev-plan":
            data = {
                **data,
                "services": [{"repo": "api", "path": ".", "type": "go", "plan_file": "plan-api.md"}],
                "implementation_order": ["api::."],
            }
        return text, data


def test_dev_plan_branches_only_planned_repo_from_the_epic_branch_before_build(
    tmp_path: Path,
    docs: Path,
    workspace: dict[str, Path],
    name_workspace: Callable[[dict[str, Path]], None],
    write: Callable[[Path, str], Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    git: Git,
) -> None:
    """When `story_services` is empty and the planner selects `api`, only `api` gets a story branch before build, cut from its epic branch."""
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

    git(two_repos["api"], "checkout", "-q", "-b", "epic/EPIC-1")
    (two_repos["api"] / "parent.go").write_text("package links\n", encoding="utf-8")
    git(two_repos["api"], "add", "-A")
    git(two_repos["api"], "commit", "-qm", "api epic commit")
    api_base_sha = git(two_repos["api"], "rev-parse", "HEAD").stdout.strip()

    git(two_repos["web"], "checkout", "-q", "-b", "ACME-1")
    (two_repos["web"] / "parent.js").write_text("export const x = 1;\n", encoding="utf-8")
    git(two_repos["web"], "add", "-A")
    git(two_repos["web"], "commit", "-qm", "parent web commit")

    agent = _SingleRepoPlanAgent(two_repos, git)
    git(docs, "checkout", "-q", "-b", "ACME-3")
    flow = make_dev(docs)

    result = drive_flow(flow, env(), agent)

    assert result.status == "passed"
    assert agent.build_start_branches == {"api": "epic/EPIC-1", "web": "ACME-1"}
    story_tree = core_config.checkout_on(two_repos["api"], "ACME-3")
    assert story_tree != two_repos["api"]
    assert git(story_tree, "rev-parse", "HEAD").stdout.strip() == api_base_sha
    assert git(two_repos["api"], "branch", "--show-current").stdout.strip() == "epic/EPIC-1"
    assert git(two_repos["web"], "branch", "--show-current").stdout.strip() == "ACME-1"
    assert git(two_repos["web"], "branch", "--list", "ACME-3").stdout.strip() == ""
