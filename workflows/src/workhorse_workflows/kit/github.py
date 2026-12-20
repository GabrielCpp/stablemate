"""GitHub access for workflow scripts: PyGithub, never the ``gh`` CLI."""
from __future__ import annotations

import logging
from pathlib import Path

from git.exc import GitError
from github import Auth, Github, GithubException

from workhorse_workflows.kit import credentials
from workhorse_workflows.kit import git as git_kit

_LOGGER = logging.getLogger(__name__)

_GITHUB_URL_PREFIXES = (
    "git@github.com:",
    "ssh://git@github.com/",
    "https://github.com/",
)


def repo_full_name_from_url(url: str) -> str | None:
    """Derive a github.com ``owner/repo`` slug from an origin URL (SSH or HTTPS)."""
    for prefix in _GITHUB_URL_PREFIXES:
        if url.startswith(prefix):
            path = url[len(prefix):]
            return path[:-4] if path.endswith(".git") else path
    return None


def github_client(token: str | None = None):
    """Return an authenticated PyGithub ``Github`` client."""
    if token:
        return Github(auth=Auth.Token(token))
    return Github()


def resolve_github_token(root: str | Path) -> str:
    """Resolve the GitHub token for the coder PR/CI steps, given the repo ``root``."""
    return credentials.github_token(root)


def resolve_repo(path: str | Path, token: str | None = None):
    """Resolve the GitHub repository for the ``origin`` at ``path``."""
    url = git_kit.origin_url(path)
    if not url:
        return None, None
    slug = repo_full_name_from_url(url)
    if not slug:
        return None, None
    try:
        return github_client(token).get_repo(slug), slug
    except GithubException:
        return None, slug


def find_open_pr(gh_repo, branch: str):
    """The first OPEN pull request on ``gh_repo`` whose head is ``branch``, or None."""
    try:
        owner = gh_repo.owner.login
        for pr in gh_repo.get_pulls(state="open", head=f"{owner}:{branch}"):
            return pr
    except GithubException:
        return None
    return None


def find_pr(gh_repo, branch: str):
    """The newest pull request on ``gh_repo`` whose head is ``branch``, open, merged or closed, or None; a refused read raises ``GithubException``."""
    owner = gh_repo.owner.login
    found = list(gh_repo.get_pulls(state="all", head=f"{owner}:{branch}", sort="created", direction="desc"))
    return found[0] if found else None


def _sanitize_git_error(exc: GitError, token: str) -> str:
    raw = getattr(exc, "stderr", "") or str(exc)
    detail = raw.strip() if isinstance(raw, str) else raw.decode("utf-8", errors="replace").strip()
    if token:
        detail = detail.replace(token, "<redacted>")
    return detail or type(exc).__name__


def _record_push_failure(message: str, errors: list[str] | None) -> bool:
    _LOGGER.warning("%s", message)
    if errors is not None:
        errors.append(message)
    return False


def push_branch(
    path: str | Path,
    token: str,
    branch: str,
    *,
    verify: bool = True,
    slug: str | None = None,
    force_lease: str | None = None,
    errors: list[str] | None = None,
) -> bool:
    """Push ``branch`` to a github.com repo over HTTPS with a transient token; ``force_lease`` is the remote tip a rewrite may replace."""
    if slug is None:
        url = git_kit.origin_url(path)
        slug = repo_full_name_from_url(url) if url else None
    if not slug:
        return _record_push_failure("origin is not a github.com remote", errors)
    push_url = f"https://github.com/{slug}.git"
    try:
        git = git_kit.open_repo(path).git
    except GitError as exc:
        return _record_push_failure(
            f"git push {branch} to {push_url} failed: {_sanitize_git_error(exc, token)}",
            errors,
        )
    git.update_environment(**{credentials.GIT_TOKEN_VAR: token})
    cred = f"credential.helper={credentials.CREDENTIAL_HELPER}"
    try:
        if force_lease:
            git(c=cred).push(f"--force-with-lease={branch}:{force_lease}", push_url, f"{branch}:{branch}")
        else:
            git(c=cred).push(push_url, f"{branch}:{branch}")
    except GitError as exc:
        return _record_push_failure(
            f"git push {branch} to {push_url} failed: {_sanitize_git_error(exc, token)}",
            errors,
        )
    if not verify:
        return True
    try:
        local_head = git.rev_parse(branch).strip()
        ls_remote = git(c=cred).ls_remote(push_url, f"refs/heads/{branch}")
    except GitError as exc:
        return _record_push_failure(
            f"git push {branch} to {push_url} failed: {_sanitize_git_error(exc, token)}",
            errors,
        )
    remote_head = ls_remote.split()[0] if ls_remote.split() else ""
    if bool(remote_head) and remote_head == local_head:
        return True
    return _record_push_failure(
        f"remote head {remote_head or '<missing>'} did not match local head {local_head}",
        errors,
    )


def sync_to_origin(path: str | Path, token: str, base: str) -> str | None:
    """Fetch ``base`` from the github.com ``origin`` over HTTPS and hard-set the local ``base`` to it (``git checkout -B <base> FETCH_HEAD``)."""
    url = git_kit.origin_url(path)
    slug = repo_full_name_from_url(url) if url else None
    if not slug:
        return None
    fetch_url = f"https://github.com/{slug}.git"
    try:
        git = git_kit.open_repo(path).git
    except GitError:
        return None
    git.update_environment(**{credentials.GIT_TOKEN_VAR: token})
    try:
        git(c=f"credential.helper={credentials.CREDENTIAL_HELPER}").fetch(fetch_url, base)
        git.checkout("-B", base, "FETCH_HEAD")
        return git.rev_parse("--short", "HEAD").strip()
    except GitError:
        return None
