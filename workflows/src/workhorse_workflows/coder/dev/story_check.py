"""The checks a repository declares for itself, run once over everything a story changed there."""
from __future__ import annotations

import logging

from git.exc import GitError
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.dev.copy import repositories
from workhorse_workflows.coder.dev.problem import clip
from workhorse_workflows.coder.dev.value import FailureReport
from workhorse_workflows.coder.run_branch.story_base import story_change
from workhorse_workflows.kit.commit_checks import failing_checks


@blueprint.node
def check_repositories(
    logger: logging.Logger, roots: list[str], story_slug: str = "", story_id: str = "", lap: int = 0
) -> list[FailureReport]:
    """Every check a repository declares that refuses what this story changed in it."""
    refs = tuple(dict.fromkeys(ref for ref in (story_id, story_slug) if ref))
    found: list[FailureReport] = []
    for repo in repositories(roots):
        try:
            change = story_change(repo, refs)
            if not change.files:
                continue
            refused = failing_checks(repo, change.base, change.files if change.narrowed else ())
        except (GitError, ValueError, OSError, RuntimeError) as exc:
            raise WorkflowFailed(f"the checks of {repo} could not run: {exc}") from exc
        logger.info("repository checks in %s, %s: %d refused", repo, change.reading, len(refused))
        found += [
            FailureReport(source="repository check", command=command, cwd=str(repo), output=clip(output), lap=lap)
            for command, output in refused
        ]
    return found


__all__ = ["check_repositories"]
