"""Moving a finished run branch onto its base in every repository, and playing the whole of it there."""
from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

from ostler import model as ostler_model
from ostler.milestone_split import check_split
from ostler.milestone_target import has_target
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.join.value import Moved, Played
from workhorse_workflows.coder.qa.value import BaseRed, StackTarget
from workhorse_workflows.coder.qa.base import play_base
from workhorse_workflows.coder.run_branch import base_branch
from workhorse_workflows.coder.run_branch.branch import book_worktree, is_artifacts_repo, repo_folders, trunk_tip
from workhorse_workflows.coder.run_branch.record import PLAY, SETTLE, flag, read_record, set_flag
from workhorse_workflows.coder.settle.value import Conflict
from workhorse_workflows.kit import find_book_root, find_repo_root
from workhorse_workflows.kit.paths import ostler_for
from workhorse_workflows.kit.worktrees import BranchHeld, checkout_of, ensure_worktree, has_branch

TIPS_FILE = "tips.json"


def _holding(branch: str, repo_dir: str, workspace: str) -> list[Path]:
    return [folder for folder in repo_folders(repo_dir, workspace) if has_branch(folder, branch)]


def _parent_tip(folder: Path, parent: str) -> str:
    """The tip of the parent while it is still being delivered here, or nothing once it is gone."""
    if is_artifacts_repo(folder):
        return parent if has_branch(folder, parent) else ""
    pr = base_branch.open_pr_of(folder, parent)
    if pr is None:
        return ""
    base_branch.fetch(folder, parent)
    return str(pr.head.sha)


def _move(logger: logging.Logger, folder: Path, branch: str) -> list[str]:
    """Bring *branch* onto its base in *folder*, going on with a replay an earlier try left open. The conflicting files when it stops."""
    tree = checkout_of(folder, branch)
    if tree is not None and base_branch.rebase_open(tree):
        if not base_branch.started_by_coder(folder, branch):
            raise RuntimeError(f"a rebase the coder did not start is open in {tree}")
        base_branch.stage_resolved(tree)
        files = base_branch.resume(folder, branch, trunk_tip(folder), None)
        if files:
            return files
    record = read_record(folder, branch)
    if record is None:
        return []
    if tree is None:
        ensure_worktree(folder, branch)
    if record.parent:
        held = _parent_tip(folder, record.parent)
        if held:
            return base_branch.catch_up(logger, folder, branch, held, None)
    trunk = trunk_tip(folder)
    files = base_branch.relaunch(logger, folder, branch, lambda _parent: False, trunk)
    return files or base_branch.catch_up(logger, folder, branch, trunk, None)


@blueprint.node
def move_branch(logger: logging.Logger, branch: str, repo_dir: str = "", workspace: str = "") -> Moved:
    """Replay the run branch onto its base in each repository that holds it: the parent while the parent is still open, else trunk."""
    folders = _holding(branch, repo_dir, workspace)
    for folder in folders:
        try:
            files = _move(logger, folder, branch)
        except (RuntimeError, BranchHeld) as exc:
            return Moved(trouble=f"{branch} could not be moved onto its base in {folder.name}: {exc}")
        if files:
            onto = flag(folder, branch, SETTLE).partition(":")[2]
            tree = checkout_of(folder, branch)
            return Moved(conflict=Conflict(branch=branch, repo=folder.name, tree=str(tree), files=files, onto=onto))
    owed = [folder.name for folder in folders if flag(folder, branch, PLAY)]
    if owed:
        logger.info("%s moved in %s since it was last proved, so it owes a play", branch, ", ".join(owed))
    return Moved(tips={str(folder): base_branch.rev(folder, branch) for folder in folders}, owed=bool(owed))


@blueprint.node
def play_branch(
    logger: logging.Logger,
    services: list[str],
    stack: StackTarget,
    folder: str,
    tips: dict[str, str],
    repo_dir: str = "",
    workspace: str = "",
) -> Played:
    """Play everything the whole branch affects at *tips*. A reading of the same tips is read back, and a play that gave none is played again."""
    out = Path(folder)
    kept = out / TIPS_FILE
    if not kept.is_file() or json.loads(kept.read_text(encoding="utf-8")) != tips:
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        kept.write_text(json.dumps(tips, indent=2) + "\n", encoding="utf-8")
    result = play_base(logger, services, stack, folder, repo_dir=repo_dir, workspace=workspace)
    for line in result.unjudged:
        logger.info("not judged: %s", line)
    if result.stopped:
        kept.unlink()
    return Played(reds=result.reds, stopped=result.stopped)


@blueprint.node
def check_final_split(
    logger: logging.Logger,
    milestone: str,
    branch: str = "",
    repo_dir: str = "",
) -> Played:
    """Verify final target-split parity for a `target/` milestone before shipping."""
    if not milestone:
        return Played()
    repo = find_repo_root(repo_dir)
    book_root = (book_worktree(branch) if branch else None) or find_book_root(repo_dir)
    found_md = next(iter(sorted(book_root.glob(f"products/*/milestones/{milestone}/milestone.md"))), None)
    if found_md is not None:
        overrides: dict[str, Path] = {"milestones": found_md.parent.parent}
        if (book_root / "epics").is_dir():
            overrides["epics"] = book_root / "epics"
        graph = ostler_model.load(book_root, start=repo, root_overrides=overrides)
    else:
        graph = ostler_for(repo_dir).graph
    found = graph.milestone_by_name(milestone)
    if found is None or not has_target(found.path.parent):
        return Played()
    report = check_split(graph, found.name, final=True)
    for note in report.drift:
        logger.info("milestone %s prose drift: %s", found.name, note)
    if report.ok:
        logger.info("milestone %s final split parity passed", found.name)
        return Played()
    logger.warning("milestone %s final split parity failed with %d error(s)", found.name, len(report.errors))
    reds = [
        BaseRed(service="milestone", journey=f"check-split --final ({found.name}) #{idx}", report=err)
        for idx, err in enumerate(report.errors, start=1)
    ]
    return Played(reds=reds)


@blueprint.node
def mark_proved(logger: logging.Logger, branch: str, repo_dir: str = "", workspace: str = "") -> None:
    """Record that the branch owes no play in any repository that holds it."""
    for folder in _holding(branch, repo_dir, workspace):
        set_flag(folder, branch, PLAY, "")
    logger.info("%s is proved on its base", branch)


__all__ = ["check_final_split", "mark_proved", "move_branch", "play_branch"]
