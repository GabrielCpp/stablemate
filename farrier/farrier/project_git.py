"""The git repository a started project lives in."""

from __future__ import annotations

from pathlib import Path

from farrier._vendor.stablemate_core.worktree import git


def head_commit(repo: Path) -> str:
    """The commit HEAD points at, or an empty string when the folder has none."""
    result = git(repo, "rev-parse", "--verify", "--quiet", "HEAD")
    return result.stdout.strip() if result is not None and result.returncode == 0 else ""


def ensure_repository(repo: Path) -> str:
    """Make *repo* a git repository with one commit, and say what was done."""
    repo.mkdir(parents=True, exist_ok=True)
    if (repo / ".git").exists():
        sha = head_commit(repo)
        if sha:
            return f"already a git repo (HEAD {sha[:8]})"
    else:
        result = git(repo, "init", "--quiet")
        if result is None or result.returncode != 0:
            detail = (result.stderr or result.stdout).strip() if result is not None else "git unavailable"
            raise SystemExit(f"error: git init failed: {detail}")
    readme = repo / "README.md"
    if not readme.exists():
        readme.write_text(f"# {repo.name}\n", encoding="utf-8")
    for argv in (("add", "-A"), ("commit", "--quiet", "-m", "Initial commit")):
        result = git(repo, *argv)
        if (result is None or result.returncode != 0) and not head_commit(repo):
            detail = (result.stderr or result.stdout).strip() if result is not None else "git unavailable"
            raise SystemExit(f"error: initial commit failed: {detail}")
    return f"git initialised with an initial commit ({head_commit(repo)[:8]}), no remote configured"
