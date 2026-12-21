"""How much a story's change grew since review first read it."""
from __future__ import annotations

import logging
from pathlib import Path

from git.exc import GitError

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.review.nodes import stored_review
from workhorse_workflows.coder.run_branch.story_base import story_base
from workhorse_workflows.kit import open_repo


def _lines(root: Path, base: str, tip: str) -> int:
    """The lines added and removed between two commits. A binary file counts none."""
    rows = open_repo(root).git.diff("--numstat", "--no-renames", base, tip).splitlines()
    return sum(int(count) for row in rows for count in row.split("\t")[:2] if count.isdigit())


@blueprint.node
def story_growth(logger: logging.Logger, spec_dir: str, refs: list[str]) -> str:
    """One sentence with the lines the story changed at its first reading and the lines it changes now, or nothing before a reading."""
    held = stored_review(spec_dir)
    if held is None or not held.first_heads:
        return ""
    built = now = 0
    for path, head in held.first_heads.items():
        root = Path(path)
        try:
            base = story_base(root, tuple(refs))
            built += _lines(root, base, head)
            now += _lines(root, base, "HEAD")
        except (GitError, ValueError, OSError) as exc:
            logger.info("the growth of the story in %s could not be read: %s", path, exc)
            return ""
    return (
        f"The story changed {built} lines when review first read it. "
        f"It changes {now} lines now, after {held.readings} reading(s)."
    )


__all__ = ["story_growth"]
