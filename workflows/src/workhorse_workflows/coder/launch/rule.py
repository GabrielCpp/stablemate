"""The launch refusals that read the repositories: a base branch GitHub does not know, a base other than the parent a branch was cut on, and a run still alive on the branch."""

from __future__ import annotations

import logging
from pathlib import Path

from workhorse.pyflow import WorkflowFailed
from workhorse.records import parse_checkpoint
from workhorse_workflows.coder.run_branch import base_branch as stacking
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.run_branch.branch import is_artifacts_repo, repo_folders, run_branch
from workhorse_workflows.coder.run_branch.record import read_record
from workhorse_workflows.coder.launch.story import launch_milestone, refuse_contradiction
from workhorse_workflows.coder.launch.value import LaunchChecked
from workhorse_workflows.kit.worktrees import has_branch


def _refuse_live(branch: str, runs: set[str]) -> None:
    for run in sorted(runs):
        folder = Path(run)
        if stacking.live(folder):
            raise WorkflowFailed(
                f"run {folder.name} is still working on {branch}. "
                "Watch it with `workhorse-coder control status`, or stop it with `workhorse-coder control stop --wait`, then launch again."
            )


def _stage_of(run: Path) -> str:
    try:
        found = parse_checkpoint((run / stacking.CHECKPOINT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "its start"
    return getattr(found, "state", "") or getattr(found, "current_id", "") or "its start"


def launch_checked(*_args: object, **_kwargs: object) -> LaunchChecked:
    """`check_launch` — a branch no book has to name."""
    return LaunchChecked(branch="milestone/dry-run")


@blueprint.node(stub=launch_checked)
def check_launch(
    logger: logging.Logger,
    mode: str = "milestone",
    milestone: str = "",
    epic: str = "",
    story: str = "",
    base_branch: str = "",
    run_dir: str = "",
    repo_dir: str = "",
    workspace: str = "",
) -> LaunchChecked:
    """Refuse a launch whose base branch or live run contradicts the repositories, before the run touches anything."""
    refuse_contradiction(mode, milestone, epic, story)
    requested = base_branch.strip()
    if mode == "milestone":
        milestone = launch_milestone(repo_dir, milestone, requested)
    branch = run_branch(repo_dir, milestone=milestone, epic=epic, story=story)
    folders = [folder for folder in repo_folders(repo_dir, workspace) if has_branch(folder, branch)]
    records = [record for folder in folders if (record := read_record(folder, branch)) is not None]
    _refuse_live(
        branch,
        {record.run for record in records if record.run} | ({run_dir} if run_dir else set()),
    )
    continuing = sorted({record.run for record in records if record.run and record.run != run_dir})
    for earlier in continuing:
        logger.info("continuing run %s at %s", Path(earlier).name, _stage_of(Path(earlier)))
    held = next((record.parent for record in records if record.parent), "")
    if records:
        merged = next((record.merged_parent for record in records if record.merged_parent), "")
        if held and requested and requested != held:
            raise WorkflowFailed(f"{branch} is stacked on {held}. Drop --base-branch or pass {held}.")
        if not held and requested and requested != merged:
            named = f"stacked on {merged}, which merged" if merged else "cut from trunk"
            raise WorkflowFailed(
                f"{branch} was {named}. Drop --base-branch" + (f" or pass {merged}." if merged else ".")
            )
        return LaunchChecked(parent=held or requested, branch=branch, milestone=milestone, continuing=continuing)
    if requested:
        code = [folder for folder in repo_folders(repo_dir, workspace) if not is_artifacts_repo(folder)]
        if not any(stacking.open_pr_of(folder, requested) is not None for folder in code):
            raise WorkflowFailed(
                f"cannot stack on '{requested}': it has no open pull request in any repository of the workspace"
            )
    return LaunchChecked(parent=requested, branch=branch, milestone=milestone)


__all__ = ["check_launch", "launch_checked"]
