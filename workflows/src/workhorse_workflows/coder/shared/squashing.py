"""Epic and all modes keep one commit per story on the run's branch: the tip before the story builds is recorded, and its commits fold into one once it passes."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from workhorse._vendor.stablemate_core import worktree
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.coder.shared import commits
from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.branches import is_artifacts_repo, repo_folders
from workhorse_workflows.coder.shared.delivery import read_record
from workhorse_workflows.coder.shared.schemas.queue import StorySquashed, StoryTips
from workhorse_workflows.kit import find_docs_root
from workhorse_workflows.kit.worktrees import has_branch, holder

TIPS_FILE = "story-tips.json"


def _rev(folder: Path, ref: str) -> str:
    done = worktree.git(folder, "rev-parse", "--verify", f"{ref}^{{commit}}")
    return done.stdout.strip() if done is not None and done.returncode == 0 else ""


def _read(path: Path) -> dict[str, object]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


@blueprint.node
def record_tips(
    logger: logging.Logger,
    story_id: str = "",
    branch: str = "",
    run_dir: str = "",
    repo_dir: str = "",
    workspace: str = "",
) -> StoryTips:
    """Record the run branch's tip in each repository that has it, unless this story's tips are already on file."""
    path = Path(run_dir) / TIPS_FILE
    held = _read(path)
    kept = held.get("tips")
    if held.get("story") == story_id and isinstance(kept, dict):
        return StoryTips(tips={str(k): str(v) for k, v in kept.items()})
    tips = {
        str(folder): _rev(folder, branch)
        for folder in repo_folders(repo_dir, workspace)
        if has_branch(folder, branch)
    }
    path.write_text(json.dumps({"story": story_id, "tips": tips}, indent=2) + "\n", encoding="utf-8")
    logger.info("recorded the tip of %s in %d repositories before %s", branch, len(tips), story_id)
    return StoryTips(tips=tips)


def _squash(logger: logging.Logger, folder: Path, branch: str, base: str, message: str) -> bool:
    head = _rev(folder, branch)
    if not head or head == base:
        return False
    tree = holder(folder, branch)
    if tree is None:
        logger.warning("%s: no checkout holds %s, its story commits stay as they are", folder.name, branch)
        return False
    reset = worktree.git(tree, "reset", "--soft", base)
    if reset is None or reset.returncode != 0:
        detail = reset.stderr.strip() if reset is not None else "git could not run"
        raise WorkflowFailed(f"cannot fold the story into one commit in {folder.name}: {detail}")
    staged = worktree.git(tree, "diff", "--cached", "--quiet", "HEAD")
    if staged is not None and staged.returncode == 0:
        return False
    done = worktree.git(tree, "commit", "--no-verify", "-q", "-m", message)
    if done is None or done.returncode != 0:
        worktree.git(tree, "reset", "--soft", head)
        detail = done.stderr.strip() if done is not None else "git could not run"
        raise WorkflowFailed(f"git refused the story commit in {folder.name}: {detail}")
    return True


@blueprint.node
def squash_story(
    logger: logging.Logger,
    story_id: str = "",
    story_path: str = "",
    story_slug: str = "",
    branch: str = "",
    run_dir: str = "",
    repo_dir: str = "",
    workspace: str = "",
) -> StorySquashed:
    """Fold the story's commits into one in each repository whose tip moved since the story began."""
    tips = _read(Path(run_dir) / TIPS_FILE)
    recorded = tips.get("tips") if tips.get("story") == story_id else None
    starts = {str(k): str(v) for k, v in recorded.items()} if isinstance(recorded, dict) else {}
    root = find_docs_root(repo_dir)
    description = commits.story_description(root, story_path, story_slug)
    squashed: list[str] = []
    for folder in repo_folders(repo_dir, workspace):
        if not has_branch(folder, branch):
            continue
        record = read_record(folder, branch)
        base = starts.get(str(folder)) or (record.fork if record is not None else "")
        if not base:
            continue
        kind = "docs" if is_artifacts_repo(folder) else "feat"
        message = commits.message(kind, commits.scope_of(folder), description, story=story_id)
        if _squash(logger, folder, branch, base, message):
            logger.info("%s: %s folded into one commit on %s", folder.name, story_id, branch)
            squashed.append(folder.name)
    return StorySquashed(squashed=squashed)


__all__ = ["record_tips", "squash_story"]
