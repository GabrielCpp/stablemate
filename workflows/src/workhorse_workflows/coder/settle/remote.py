"""What GitHub says of each delivery's pull requests, and the writes settle makes there."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from github import GithubException
from pydantic import BaseModel

from workhorse_workflows.kit import (
    find_pr,
    origin_url,
    push_branch,
    resolve_github_token,
    resolve_repo,
)

State = Literal["none", "open", "merged", "closed"]


class PrView(BaseModel):
    """One branch's newest pull request in one repository."""

    state: State = "none"
    head: str = ""
    base: str = ""
    url: str = ""


class RepoRead(BaseModel):
    """The pull requests of one repository's branches, or why they could not be read."""

    name: str
    error: str = ""
    prs: dict[str, PrView] = {}


def _view(found) -> PrView:
    if found is None:
        return PrView()
    if str(found.state) == "open":
        state: State = "open"
    elif getattr(found, "merged", False):
        state = "merged"
    else:
        state = "closed"
    return PrView(state=state, head=str(found.head.sha), base=str(found.base.ref), url=str(getattr(found, "html_url", "")))


def _client(folder: Path):
    token = resolve_github_token(folder)
    if not token:
        return None, f"no GitHub token for {folder.name}"
    gh_repo, _ = resolve_repo(folder, token)
    if gh_repo is None:
        return None, f"GitHub unreachable for {folder.name}"
    return gh_repo, ""


def read_repo(folder: Path, branches: list[str]) -> RepoRead:
    """The newest pull request of each of *branches* in *folder*'s repository; a repository with no origin reads as having none."""
    if not origin_url(folder):
        return RepoRead(name=folder.name, prs={branch: PrView() for branch in branches})
    gh_repo, why = _client(folder)
    if gh_repo is None:
        return RepoRead(name=folder.name, error=why)
    prs: dict[str, PrView] = {}
    for branch in branches:
        try:
            prs[branch] = _view(find_pr(gh_repo, branch))
        except GithubException as exc:
            return RepoRead(name=folder.name, error=f"GitHub refused {folder.name}: {getattr(exc, 'status', '')}".strip())
    return RepoRead(name=folder.name, prs=prs)


def edit_pr(folder: Path, branch: str, *, base: str = "", close: bool = False) -> bool:
    """Point *branch*'s newest open pull request at *base*, or close it; False when GitHub refuses."""
    gh_repo, _ = _client(folder)
    if gh_repo is None:
        return False
    try:
        found = find_pr(gh_repo, branch)
        if found is None or str(found.state) != "open":
            return True
        if close:
            found.edit(state="closed")
        elif base and str(found.base.ref) != base:
            found.edit(base=base)
    except GithubException:
        return False
    return True


def push(folder: Path, branch: str, lease: str = "") -> bool:
    """Push *branch* to origin, replacing only the tip *lease* names when one is given."""
    token = resolve_github_token(folder)
    if not token:
        return False
    return bool(push_branch(folder, token, branch, verify=False, force_lease=lease or None))


__all__ = ["PrView", "RepoRead", "edit_pr", "push", "read_repo"]
