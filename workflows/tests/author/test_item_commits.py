"""Each work item an author run finishes lands in its own commit."""
from __future__ import annotations

import subprocess
from pathlib import Path

from author.test_workflow import (
    EPIC,
    SLUGS,
    _Agent,
    _commit,
    _commit_count,
    _drive,
    _env,
    _name,
    artifacts,
    backlogged,
    okf_stories,
)

__all__ = ["artifacts", "backlogged"]


def _subjects(repo: Path, count: int) -> list[str]:
    """The subjects of the last *count* commits, oldest first."""
    out = subprocess.run(
        ["git", "log", f"-{count}", "--reverse", "--pretty=%s"], cwd=repo, check=True, capture_output=True, text=True
    )
    return out.stdout.splitlines()


def test_each_work_item_lands_in_its_own_commit_where_epics_are_tracked(
    backlogged: Path, artifacts: Path, tmp_path: Path
) -> None:
    ignore = artifacts / ".gitignore"
    ignore.write_text(
        "".join(line for line in ignore.read_text(encoding="utf-8").splitlines(keepends=True) if line.strip() != "epics/"),
        encoding="utf-8",
    )
    _commit(artifacts, "track epics")
    before = _commit_count(artifacts)

    _drive(_env(tmp_path), _Agent(backlogged))

    epic = _name(EPIC)
    stories = {str(s["id"]): str(s["slug"]) for s in okf_stories(backlogged)}
    assert _subjects(artifacts, _commit_count(artifacts) - before) == [
        "author: account-access — epic split",
        f"author: {epic} — epic",
        f"author: {epic} — story-split",
        *[f"author: {epic} — {slug}" for slug in SLUGS],
        "author: milestone account-access",
    ]
    for back, slug in enumerate(reversed(SLUGS), start=1):
        shipped = subprocess.run(
            ["git", "show", "--name-only", "--pretty=format:", f"HEAD~{back}"],
            cwd=artifacts, check=True, capture_output=True, text=True,
        ).stdout.split()
        assert any(path.endswith("/story.md") and stories.get(Path(path).parent.name) == slug for path in shipped), shipped
