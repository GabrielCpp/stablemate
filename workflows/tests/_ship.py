"""The doubles the ship tests share: the pull requests, CI and the push on one side, the fixing turn on the other."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import pytest
from _answering import Operator
from workhorse.pyflow import Blueprint

from workhorse_workflows.coder.ship.value import CiChecks, CiStatus, PushOutcome
from workhorse_workflows.coder.ship.value import RunPrs
from workhorse_workflows.coder.ship import ship as ship_module

BRANCH = "run/r1"
ANSWER = "the secret is rotated, run the job again"
NOTE = "the fix needs a secret this token cannot read"
PR_URL = "https://example.com/{name}/pull/1"

type PushStatus = Literal["pushed", "unavailable", "failed"]


class Hub:
    """The GitHub side of one run: the repos that get a pull request, what CI says of each, and what crossed."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        repos: list[Path],
        verdicts: dict[str, list[CiStatus]] | None = None,
        pushes: list[PushStatus] | None = None,
        open_failures: list[list[str]] | None = None,
    ) -> None:
        self.repos = repos
        self.verdicts = {name: list(found) for name, found in (verdicts or {}).items()}
        self.pushes: list[PushStatus] = list(pushes or ["pushed"])
        self.open_failures: list[list[str]] = [list(item) for item in (open_failures or [])]
        self.events: list[tuple[str, str]] = []
        blueprint = Blueprint("ship-test")
        hub = self

        @blueprint.node
        def open_run_prs(
            logger: Any, branch: str = "", base_branch: str = "main", repo_dir: str = "", workspace: str = "", run_id: str = "", proof: str = ""
        ) -> RunPrs:
            hub.events.append(("open", base_branch))
            current_failures = hub.open_failures.pop(0) if hub.open_failures else []
            if current_failures:
                return RunPrs(status="skipped", failures=current_failures)
            urls = [PR_URL.format(name=path.name) for path in hub.repos]
            return RunPrs(
                status="opened" if urls else "skipped", pr_urls=urls, repo_dirs=[str(path) for path in hub.repos]
            )

        @blueprint.node
        def poll_pr_checks(logger: Any, repo_dir: str, branch: str, pr_number: str = "") -> CiChecks:
            name = Path(repo_dir).name
            hub.events.append(("poll", name))
            queue = hub.verdicts.get(name, ["passed"])
            status = queue.pop(0) if len(queue) > 1 else queue[0]
            return CiChecks(status=status, summary=f"{name} is {status}")

        @blueprint.node
        def push_ci_fix(logger: Any, repo_dir: str, branch: str, rebased: bool = False) -> PushOutcome:
            hub.events.append(("push", Path(repo_dir).name))
            status = hub.pushes.pop(0) if len(hub.pushes) > 1 else hub.pushes[0]
            return PushOutcome(status=status, notes=f"{status} {branch}")

        monkeypatch.setattr(ship_module, "open_run_prs", open_run_prs)
        monkeypatch.setattr(ship_module, "poll_pr_checks", poll_pr_checks)
        monkeypatch.setattr(ship_module, "push_ci_fix", push_ci_fix)


class Owner:
    """The scripted agent: the fixing turn answers each status in turn, and no other turn is expected."""

    def __init__(self, *statuses: str) -> None:
        self.statuses = list(statuses) or ["fixed"]
        self.turns: list[dict[str, Any]] = []

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        assert Path(node.prompt).stem == "ship", node.prompt
        self.turns.append(ctx.as_dict())
        status = self.statuses[min(len(self.turns), len(self.statuses)) - 1]
        return f"(scripted) {node.prompt}", {"status": status, "notes": NOTE}


def operator() -> Operator:
    return Operator(ANSWER)


def api_repo(named_repo: Callable[[str, Path], Path], tmp_path: Path) -> Path:
    return named_repo("api", tmp_path / "ws")
