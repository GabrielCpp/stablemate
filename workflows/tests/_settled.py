"""What the settle tests stand GitHub in with: pull requests that follow the local bare origins, and a push that honours a lease."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

from _stacked import Git


class Github:
    """The pull requests GitHub would report by repository folder name and head branch, and the pushes it took."""

    def __init__(self, git: Git) -> None:
        self.git = git
        self.prs: dict[tuple[str, str], SimpleNamespace] = {}
        self.edits: list[tuple[str, str, str]] = []
        self.pushes: list[tuple[str, str, str]] = []
        self.refused: set[str] = set()
        self.unreachable: set[str] = set()
        self.tokenless: set[str] = set()
        self.on_edit: Callable[[], object] | None = None
        self.seen_at_edit: list[object] = []

    def bare(self, repo: Path) -> Path:
        return Path(self.git(repo, "remote", "get-url", "origin").stdout.strip())

    def origin_tip(self, repo: Path, branch: str) -> str:
        done = subprocess.run(
            ["git", "-C", str(self.bare(repo)), "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"],
            capture_output=True,
            text=True,
            check=False,
        )
        return done.stdout.strip()

    def open(self, repo: Path, branch: str, base: str = "main") -> SimpleNamespace:
        found = SimpleNamespace(
            state="open",
            merged=False,
            head=SimpleNamespace(sha=self.origin_tip(repo, branch)),
            base=SimpleNamespace(ref=base),
            html_url=f"https://example.com/{repo.name}/{branch}",
        )

        def edit(*, base: str | None = None, state: str | None = None) -> None:
            if self.on_edit is not None:
                self.seen_at_edit.append(self.on_edit())
            if base is not None:
                found.base.ref = base
                self.edits.append((repo.name, branch, base))
            if state is not None:
                found.state = state
                self.edits.append((repo.name, branch, state))

        found.edit = edit
        self.prs[(repo.name, branch)] = found
        return found

    def merge(self, repo: Path, branch: str) -> None:
        found = self.prs[(repo.name, branch)]
        found.state, found.merged = "closed", True

    def close(self, repo: Path, branch: str) -> None:
        self.prs[(repo.name, branch)].state = "closed"

    def push(self, path, _token, branch, *, verify=True, slug=None, force_lease=None) -> bool:
        repo = Path(path)
        args = ["push", "-q"]
        if force_lease:
            args.append(f"--force-with-lease={branch}:{force_lease}")
        done = subprocess.run(
            ["git", "-C", str(repo), *args, str(self.bare(repo)), f"{branch}:{branch}"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.pushes.append((repo.name, branch, force_lease or ""))
        if done.returncode != 0:
            return False
        found = self.prs.get((repo.name, branch))
        if found is not None and found.state == "open":
            found.head.sha = self.origin_tip(repo, branch)
        return True


def install(monkeypatch, hub: Github) -> None:
    """Replace the seams the settle package reads GitHub through."""
    from workhorse_workflows.coder.settle import remote
    from workhorse_workflows.coder.run_branch import base_branch as stacking

    def token(path):
        return "" if Path(path).name in hub.tokenless else "token"

    def resolve(path, _token=None):
        if Path(path).name in hub.unreachable:
            return None, ""
        return SimpleNamespace(name=Path(path).name), "o/r"

    def find(gh, branch):
        if gh.name in hub.refused:
            from github import GithubException

            raise GithubException(403, {}, {})
        return hub.prs.get((gh.name, branch))

    monkeypatch.setattr(remote, "resolve_github_token", token)
    monkeypatch.setattr(remote, "resolve_repo", resolve)
    monkeypatch.setattr(remote, "find_pr", find)
    monkeypatch.setattr(remote, "push_branch", hub.push)
    monkeypatch.setattr(stacking, "resolve_github_token", token)
    monkeypatch.setattr(stacking, "resolve_repo", resolve)
    monkeypatch.setattr(
        stacking,
        "find_open_pr",
        lambda gh, branch: next(
            (found for (name, head), found in hub.prs.items() if name == gh.name and head == branch and found.state == "open"),
            None,
        ),
    )
