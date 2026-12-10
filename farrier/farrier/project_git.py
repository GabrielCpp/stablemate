"""The git repository a started project lives in."""

from __future__ import annotations

import subprocess
from pathlib import Path


def _git(repo: Path, *argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *argv], capture_output=True, text=True, check=False, timeout=120
    )


def head_commit(repo: Path) -> str:
    """The commit HEAD points at, or an empty string when the folder has none."""
    result = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD")
    return result.stdout.strip() if result.returncode == 0 else ""


def ensure_repository(repo: Path) -> str:
    """Make *repo* a git repository with one commit, and say what was done."""
    repo.mkdir(parents=True, exist_ok=True)
    if (repo / ".git").exists():
        sha = head_commit(repo)
        if sha:
            return f"already a git repo (HEAD {sha[:8]})"
    else:
        result = _git(repo, "init", "--quiet")
        if result.returncode != 0:
            raise SystemExit(f"error: git init failed: {(result.stderr or result.stdout).strip()}")
    readme = repo / "README.md"
    if not readme.exists():
        readme.write_text(f"# {repo.name}\n", encoding="utf-8")
    for argv in (("add", "-A"), ("commit", "--quiet", "-m", "Initial commit")):
        result = _git(repo, *argv)
        if result.returncode != 0 and not head_commit(repo):
            raise SystemExit(f"error: initial commit failed: {(result.stderr or result.stdout).strip()}")
    return f"git initialised with an initial commit ({head_commit(repo)[:8]}), no remote configured"
