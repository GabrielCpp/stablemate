"""The doubles the `fix_ci` lane tests share: the scripted agent, the GitHub boundary and the two repos."""
from __future__ import annotations

import json
import subprocess
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from workhorse.pyflow import Blueprint
from workhorse.pyflow.engine import RunEnv
from workhorse.runner.failure import TurnDeadlineExceeded

from workhorse_workflows.coder.shared import ci as ci_nodes
from workhorse_workflows.coder.shared.schemas.pr import MergeOutcome

EPIC = "EPIC-1"
BRANCH = f"epic/{EPIC}"

RED: tuple[int, int, int, str] = (1, 0, 1, "build#7(failure)")
GREEN: tuple[int, int, int, str] = (1, 0, 0, "")

OWNER_NOTE = "the fix needs a secret this token cannot read"
OPERATOR_ANSWER = "The secret is rotated now. Re-run the job."


def lay_repos(
    tmp_path: Path,
    repo: Path,
    git: Callable[..., subprocess.CompletedProcess],
    name_workspace: Callable[[dict[str, Path]], None],
) -> dict[str, Path]:
    """Two real repos and the named workspace that lists them, in order."""
    root = tmp_path / "ws"
    root.mkdir()
    paths: dict[str, Path] = {}
    for name in ("api", "web"):
        path = root / name
        path.mkdir()
        git(path, "init", "-q", "-b", "main")
        (path / "README.md").write_text(f"# {name}\n", encoding="utf-8")
        git(path, "add", "-A")
        git(path, "commit", "-qm", "Initial commit")
        git(path, "branch", BRANCH)
        paths[name] = path

    name_workspace(paths)
    return {"docs": repo, **paths}


class Turn:
    """The scripted agent: the CI owner, and a resolver that always escalates."""

    def __init__(self, *statuses: str, cut: tuple[str, ...] = ()) -> None:
        self.statuses = list(statuses) or ["fixed"]
        self.cut = set(cut)
        self.stems: list[str] = []
        self.calls: list[dict[str, Any]] = []
        self.nodes: list[Any] = []
        self.every_node: list[Any] = []
        self.every_kwargs: list[dict[str, Any]] = []

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        stem = Path(node.prompt).stem
        self.stems.append(stem)
        self.every_node.append(node)
        self.every_kwargs.append(kwargs)
        if stem in self.cut:
            self.cut.discard(stem)
            raise TurnDeadlineExceeded(stem, node.deadline, node.deadline + 1.0)
        if stem == "resolve-operator":
            return f"(scripted) {node.prompt}", {
                "decision": "escalated",
                "summary": "only the operator can decide this",
            }
        self.calls.append(ctx.as_dict())
        self.nodes.append(node)
        status = self.statuses[min(len(self.calls), len(self.statuses)) - 1]
        return f"(scripted) {node.prompt}", {"status": status, "notes": OWNER_NOTE}

    def counts(self) -> Counter[str]:
        return Counter(self.stems)


class GitHub:
    """The GitHub boundary, scripted at its four exits, and recording what crossed them."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        runs: list[tuple[int, int, int, str]],
        push_ok: bool = True,
    ) -> None:
        self.runs = list(runs)
        self.push_ok = push_ok
        self.polls = 0
        self.pr_refs: list[str] = []
        self.pushes: list[tuple[str, str]] = []
        self.leases: list[str | None] = []
        monkeypatch.setattr(ci_nodes, "resolve_github_token", lambda root: "t0ken")
        monkeypatch.setattr(
            ci_nodes, "origin_url", lambda root: f"https://github.com/example-org/{Path(root).name}.git"
        )
        monkeypatch.setattr(
            ci_nodes, "resolve_repo", lambda root, token: (self, f"example-org/{Path(root).name}")
        )
        monkeypatch.setattr(ci_nodes, "_resolve_pr", self._pr)
        monkeypatch.setattr(ci_nodes, "_poll_runs", self._poll)
        monkeypatch.setattr(ci_nodes, "push_branch", self._push)

    def _pr(self, repo: Any, pr_ref: str) -> Any:
        self.pr_refs.append(pr_ref)
        return SimpleNamespace(head=SimpleNamespace(sha="c0ffee1"))

    def _poll(self, repo: Any, head_sha: str) -> tuple[int, int, int, str]:
        reply = self.runs[min(self.polls, len(self.runs) - 1)]
        self.polls += 1
        return reply

    def _push(self, path: Any, token: str, branch: str, force_lease: str | None = None) -> bool:
        self.pushes.append((Path(path).name, branch))
        self.leases.append(force_lease)
        return self.push_ok


def answers(
    seen: list[tuple[Path, str]], then: Callable[[], object] = lambda: None
) -> Callable[..., None]:
    """A stand-in for the human the `Await` is waiting on, who may fix something first."""

    def answered(path: Path, **kwargs: Any) -> None:
        then()
        seen.append((path, path.read_text(encoding="utf-8")))
        path.write_text(f"STATUS: ANSWERED\n\n{OPERATOR_ANSWER}\n", encoding="utf-8")

    return answered


def walk(run_env: RunEnv) -> list[str]:
    """The repos this run picked, in order — `select_ci_repo`'s last `processed` list."""
    output = run_env.writer.run_dir / "select_ci_repo" / "output.json"
    return json.loads(output.read_text(encoding="utf-8"))["processed"]


def merging(merges: list[str], landed: dict[str, bool]) -> Any:
    """`merge_pr`, refused until something lands the branch."""

    @Blueprint("merge-test").node
    def merge_pr(
        logger: Any, branch: str = "", base_branch: str = "main", repo_dir: str = ""
    ) -> MergeOutcome:
        merges.append(branch)
        if landed["yes"]:
            return MergeOutcome(merge_status="merged", base_branch=base_branch)
        return MergeOutcome(merge_status="failed", base_branch=base_branch)

    return merge_pr


class Resolving(Turn):
    """The merge turn, which lands the branch whenever it reports `fixed`."""

    def __init__(self, landed: dict[str, bool], *statuses: str) -> None:
        super().__init__(*statuses)
        self.landed = landed

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        prompt, reply = super().__call__(node, ctx, *args, **kwargs)
        if reply.get("status") == "fixed":
            self.landed["yes"] = True
        return prompt, reply
