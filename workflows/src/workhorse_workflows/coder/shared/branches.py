"""The run branch and the code repos put on it: its name, its base, and cutting it."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from workhorse._vendor.stablemate_core import book_branch, config as core_config
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.plan import get_affected_repos, plan_context
from workhorse_workflows.coder.shared.schemas.dev import BranchOutcome
from workhorse_workflows.coder.shared.schemas.queue import RunBranch
from workhorse_workflows.kit import (
    active_branch,
    branch_exists,
    checkout,
    current_branch,
    default_branch,
    find_docs_root,
    find_repo_root,
    get_repo_config,
    local_branch_exists,
    resolve_workspace,
)

EPIC_PREFIX = "feat/"


def epic_branch(epic: str) -> str:
    """The `feat/<name>` branch a run's work lives on, and the one its PR is opened from."""
    return f"{EPIC_PREFIX}{epic}" if epic else ""


def epic_of_branch(branch: str) -> str:
    """The epic an epic branch belongs to — `epic_branch` read the other way."""
    return branch.removeprefix(EPIC_PREFIX)


def _resolve_trunk(root: Path) -> str:
    """The repo's trunk: `origin/HEAD`, else local `main`, else local `master`, else `main`."""
    trunk = default_branch(root)
    if trunk:
        return trunk
    if branch_exists(root, "main"):
        return "main"
    if branch_exists(root, "master"):
        return "master"
    return "main"


def _resolve_base(logger: logging.Logger, root: Path) -> str:
    """The branch the run's PR targets: the active branch, or trunk when that is a feature branch."""
    base = active_branch(root)
    if not base or base.startswith((EPIC_PREFIX, "rewrite/")):
        base = _resolve_trunk(root)
    logger.info("base branch is '%s'", base)
    return base


def _branch_repo(
    repo_path: Path,
    repo_name: str,
    branch: str,
    logger: logging.Logger,
    *,
    start_point: str = "",
) -> str:
    """Put one repo on `branch`: `branched`, `already_on_branch` or `skipped`."""
    if not (repo_path / ".git").exists():
        logger.warning("%s: not a git repo, skipping", repo_name)
        return "skipped"
    if current_branch(repo_path) == branch:
        logger.info("%s: already on %s", repo_name, branch)
        return "already_on_branch"
    if local_branch_exists(repo_path, branch):
        checkout(repo_path, branch)
        logger.info("%s: checked out existing %s", repo_name, branch)
    else:
        if not checkout(repo_path, branch, create=True, start_point=start_point):
            raise WorkflowFailed(
                f"cannot cut {branch} in {repo_name} from {start_point or 'HEAD'}"
            )
        logger.info(
            "%s: created %s%s",
            repo_name,
            branch,
            f" from {start_point}" if start_point else "",
        )
    return "branched"


def _stack_start_ref(repo_path: Path, requested_base: str) -> str | None:
    """The git ref in `repo_path` for `requested_base`, or None when the repo lacks that branch."""
    if local_branch_exists(repo_path, requested_base):
        return requested_base
    remote_ref = f"origin/{requested_base}"
    if branch_exists(repo_path, remote_ref):
        return remote_ref
    return None


def _repo_trunk(repo_path: Path, repo_name: str, repos: dict[str, Any]) -> str:
    declared = get_repo_config(repo_name, "base_branch", repos=repos)
    if declared:
        return declared
    for candidate in ("develop", "main", "master"):
        if branch_exists(repo_path, candidate):
            return candidate
    return _resolve_trunk(repo_path)


def is_artifacts_repo(folder: Path) -> bool:
    """Whether *folder* is a checkout of the repository that tracks the artifacts folder."""
    top = core_config.artifacts_toplevel()
    return top is not None and core_config.repository_identity(folder).main_folder == top


def book_worktree(branch: str) -> Path | None:
    """The worktree of the artifacts repository checked out on *branch*, or None when there is none."""
    top = core_config.artifacts_toplevel()
    if top is None:
        return None
    found = core_config.checkout_on(top, branch)
    return found if found != top else None


def land_book(logger: logging.Logger, branch: str) -> None:
    """Land the book branch on the artifacts base and log what happened; a refusal is only logged."""
    try:
        landing, _ = book_branch.close_book_branch(branch)
    except core_config.ConfigError as exc:
        logger.warning("the book branch %s did not land: %s", branch, exc)
        return
    files = f" ({', '.join(landing.files)})" if landing.files else ""
    logger.info("book %s %s: %s%s", landing.action, branch, landing.reason, files)


@blueprint.node
def cut_run_branch(
    logger: logging.Logger,
    name: str = "",
    repo_dir: str = "",
    workspace: str = "",
    base_branch: str = "",
) -> RunBranch:
    """Put the docs repo on `feat/<name>`, the one branch every item of the run lands on, and open the book branch beside it."""
    docs_root = find_docs_root(repo_dir)
    repo = find_repo_root(repo_dir)
    identity = core_config.repository_identity(repo)
    requested = base_branch.strip()
    if not requested:
        if identity.folder != identity.main_folder:
            branch = current_branch(repo)
            logger.info("a worktree run keeps its branch %s; nothing is cut", branch)
            book_branch.open_book_branch(repo, branch)
            return RunBranch(base_branch=_resolve_base(logger, docs_root), branch=branch)
        base = _resolve_base(logger, docs_root)
        branch = epic_branch(name)
        if not is_artifacts_repo(docs_root):
            if _branch_repo(docs_root, docs_root.name, branch, logger) == "skipped":
                raise WorkflowFailed(f"cannot cut {branch}: {docs_root} is not a git repo")
        book_branch.open_book_branch(repo, branch)
        return RunBranch(base_branch=base, branch=branch)

    repos = resolve_workspace(workspace, repo_dir)
    candidates: list[tuple[str, Path, str]] = []
    if not is_artifacts_repo(docs_root):
        if not (docs_root / ".git").exists():
            raise WorkflowFailed(f"cannot cut {epic_branch(name)}: {docs_root} is not a git repo")
        candidates.append((docs_root.name, docs_root, _resolve_trunk(docs_root)))
    seen = {path.resolve() for _, path, _ in candidates}
    for repo_name, info in repos.items():
        repo_path = Path(info.get("path", ""))
        if not (repo_path / ".git").exists() or repo_path.resolve() in seen:
            continue
        seen.add(repo_path.resolve())
        candidates.append((repo_name, repo_path, _repo_trunk(repo_path, repo_name, repos)))

    resolved_refs = {
        path.resolve(): _stack_start_ref(path, requested) for _, path, _ in candidates
    }
    if not any(ref is not None for ref in resolved_refs.values()):
        raise WorkflowFailed(
            f"cannot stack on '{requested}': branch does not exist in any target repository"
        )
    if identity.folder != identity.main_folder:
        branch = current_branch(repo)
        logger.info("a worktree run keeps its branch %s stacked on %s", branch, requested)
        book_branch.open_book_branch(repo, branch)
        return RunBranch(base_branch=requested, branch=branch)

    branch = epic_branch(name)
    for repo_name, repo_path, fallback in candidates:
        start_ref = resolved_refs[repo_path.resolve()]
        if start_ref is None:
            start_ref = fallback if branch_exists(repo_path, fallback) else ""
        _branch_repo(repo_path, repo_name, branch, logger, start_point=start_ref)
    book_branch.open_book_branch(repo, branch)
    return RunBranch(base_branch=requested, branch=branch)


@blueprint.node
def branch_code_repos(
    logger: logging.Logger,
    spec_dir: str = "",
    branch: str = "",
    repo_dir: str = "",
    workspace: str = "",
    plan: dict[str, Any] | None = None,
    base_branch: str = "",
) -> BranchOutcome:
    """Put every code repo the plan names onto the run branch."""
    docs_root = find_docs_root(repo_dir)
    repos = resolve_workspace(workspace, repo_dir)
    plan_ctx, _ = plan_context(plan, spec_dir, docs_root, repos, logger)

    if not branch:
        if (docs_root / ".git").exists():
            branch = current_branch(docs_root)
        else:
            branch = "main"
            logger.warning(
                "docs root %s is not a git repo and no branch given — defaulting to 'main'",
                docs_root,
            )

    requested = base_branch.strip()
    branched: list[str] = []
    already: list[str] = []
    for repo_name in get_affected_repos(plan_ctx, repos):
        repo_path = Path(repos[repo_name]["path"])
        if repo_path == docs_root:
            continue
        start_ref = ""
        if requested:
            start_ref = _stack_start_ref(repo_path, requested) or ""
            if not start_ref:
                fallback = _repo_trunk(repo_path, repo_name, repos)
                start_ref = fallback if branch_exists(repo_path, fallback) else ""
        result = _branch_repo(repo_path, repo_name, branch, logger, start_point=start_ref)
        if result == "branched":
            branched.append(repo_name)
        elif result == "already_on_branch":
            already.append(repo_name)

    return BranchOutcome(branched=branched, already_on_branch=already)


__all__ = [
    "book_worktree",
    "branch_code_repos",
    "cut_run_branch",
    "epic_branch",
    "epic_of_branch",
    "is_artifacts_repo",
    "land_book",
]
