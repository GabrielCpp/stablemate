"""What a relaunch of an existing branch asks and does: the questions it parks on and the replay of the code and book branches."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from workhorse._vendor.stablemate_core import config as core_config
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.coder.run_branch import base_branch
from workhorse_workflows.kit.worktrees import has_branch


def stray_question(folder: Path) -> str:
    """What the run asks when a folder sits where its worktree goes and git does not list it."""
    return f"{folder} is in the way of a worktree and git does not list it. Move or delete it, then answer."


def conflict_question(branch: str, repo: str, files: list[str]) -> str:
    """What the run asks when moving its branch onto trunk stopped on conflicts."""
    return (
        f"Moving {branch} onto trunk in {repo} stopped on conflicts in {', '.join(files)}. "
        "Resolve and stage them in its worktree, then answer."
    )


def book_relaunch(logger: logging.Logger, branch: str, trunk_of: Callable[[Path], str]) -> list[str]:
    top = core_config.artifacts_toplevel()
    if top is None or not has_branch(top, branch):
        return []
    return base_branch.relaunch(logger, top, branch, lambda parent: has_branch(top, parent), trunk_of(top))


def relaunch_code(logger: logging.Logger, main: Path, branch: str, trunk: str) -> list[str]:
    try:
        return base_branch.relaunch(
            logger,
            main,
            branch,
            lambda parent: base_branch.open_pr_of(main, parent) is not None,
            trunk,
        )
    except RuntimeError as exc:
        raise WorkflowFailed(str(exc)) from exc
