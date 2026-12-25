"""Conventional Commit subjects for everything the coder workflow writes to git."""
from __future__ import annotations

import re
from pathlib import Path

from workhorse._vendor.stablemate_core import config as core_config
from workhorse_workflows.kit import open_repo

SUBJECT_LIMIT = 72

_SCOPE_STRIP = re.compile(r"[^a-z0-9._-]+")

_HEADING_LABEL = re.compile(r"^(story|epic)\s*[:–—-]\s*", re.IGNORECASE)


def scope(name: str) -> str:
    """The Conventional Commit scope for a repo/package name (`""` when nothing survives)."""
    cleaned = _SCOPE_STRIP.sub("-", name.strip().lower()).strip("-.")
    return cleaned


def scope_of(root: Path) -> str:
    """The scope of the repository *root* is a checkout of, whichever worktree of it that is."""
    return scope(core_config.repository_identity(root).main_folder.name)


def describe(text: str) -> str:
    """Normalize a story heading into a Conventional Commit description."""
    stripped = " ".join(text.split()).rstrip(".")
    if not stripped:
        return ""
    head, _, tail = stripped.partition(" ")
    if head[1:].islower() or not head[1:]:
        head = head[0].lower() + head[1:]
    return f"{head} {tail}".strip()


def subject(
    kind: str,
    package: str,
    description: str,
    marker: str = "",
) -> str:
    """Build a Conventional Commit subject with a protected status suffix."""
    head = f"{kind}({package})" if package else kind
    body = describe(description) or "no description"
    suffixes = [marker] if marker else []
    tail = f" {' '.join(suffixes)}" if suffixes else ""
    budget = SUBJECT_LIMIT - len(f"{head}: {tail}")
    if len(body) > budget:
        body = body[: max(budget, 0)].rstrip(" -–—:,") or body.split(" ")[0]
    return f"{head}: {body}{tail}"


SETUP_SUBJECT = subject("chore", "", "install the agent files")


def after_setup(root: str | Path, base: str) -> str:
    """The commit a story's own work starts from: the run's commit of the agent files when it is the first after *base*, else *base*."""
    first = open_repo(root).git.log("--reverse", "--first-parent", "--format=%H %s", f"{base}..HEAD").split("\n")[0]
    sha, _, said = first.partition(" ")
    return sha if said == SETUP_SUBJECT else base


def message(
    kind: str,
    package: str,
    description: str,
    marker: str = "",
    story: str = "",
) -> str:
    """A Conventional Commit subject plus the `Story:` trailer."""
    lines = [subject(kind, package, description, marker)]
    if story:
        lines.extend(["", f"Story: {story}"])
    return "\n".join(lines)


def story_description(root: Path, story_path: str, fallback: str = "") -> str:
    """The story's `# ` heading, normalized — what its commit and its PR title both say."""
    full = root / story_path if story_path else None
    if full is not None and full.is_file():
        try:
            for line in full.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped.startswith("# "):
                    described = describe(_HEADING_LABEL.sub("", stripped[2:].strip()))
                    if described:
                        return described
                    break
        except OSError:
            pass
    return describe(fallback)


__all__ = ["SETUP_SUBJECT", "SUBJECT_LIMIT", "after_setup", "describe", "message", "scope", "story_description", "subject"]
