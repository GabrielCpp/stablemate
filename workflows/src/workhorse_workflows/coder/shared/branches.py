"""The run branch and the code repos put on it: its name, its base, and cutting it."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from ostler import Ostler
from workhorse._vendor.stablemate_core import book_branch, config as core_config, worktree
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.coder.shared import relaunching, stacking
from workhorse_workflows.coder.shared.blueprint import blueprint
from workhorse_workflows.coder.shared.plan import get_affected_repos, plan_context
from workhorse_workflows.coder.shared.schemas.dev import BranchOutcome
from workhorse_workflows.coder.shared.delivery import record_cut
from workhorse_workflows.coder.shared.schemas.queue import StoryCheckout
from workhorse_workflows.coder.shared.schemas.story import ActiveWorktree
from workhorse_workflows.coder.shared.story import resolve_story
from workhorse_workflows.kit import (
    active_branch,
    branch_exists,
    current_branch,
    default_branch,
    find_docs_root,
    find_repo_root,
    get_repo_config,
    local_branch_exists,
    resolve_workspace,
    run_tool,
)
from workhorse_workflows.kit.worktrees import (
    BranchHeld,
    ensure_branch,
    ensure_worktree,
    has_branch,
    main_folder,
    prune_worktrees,
    stray_folder,
)

EPIC_PREFIX = "epic/"
STORY_PREFIX = "story/"
RUN_PREFIX = "coder/"


def held_question(checkouts: list[str], branch: str) -> str:
    """What the run asks the operator when a checkout of theirs has a branch the run needs."""
    where = ", ".join(checkouts)
    return f"Switch {where} off {branch} so the run can work on it."


def run_branch(repo_dir: str, mode: str, epic: str, story: str, run_id: str) -> str:
    """The one branch a run works on: the story's in story mode, the epic's in epic mode, the run's own in mode all."""
    if mode == "all":
        return f"{RUN_PREFIX}{run_id}"
    facade = Ostler(find_docs_root(repo_dir))
    if mode == "story":
        _, found = resolve_story(facade, story)
        return facade.branch(found.eid)
    try:
        return facade.branch(epic)
    except ValueError as exc:
        raise WorkflowFailed(str(exc)) from exc


def resolve_trunk(root: Path) -> str:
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
    if not base or base.startswith((EPIC_PREFIX, STORY_PREFIX, RUN_PREFIX, "rewrite/")):
        base = resolve_trunk(root)
    logger.info("base branch is '%s'", base)
    return base


def stack_start_ref(repo_path: Path, requested_base: str) -> str | None:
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
    return resolve_trunk(repo_path)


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


def _sha(repo: Path, ref: str) -> str:
    done = worktree.git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")
    if done is None or done.returncode != 0:
        raise RuntimeError(f"{ref} does not resolve in {repo}")
    return done.stdout.strip()


def _cut(repo: Path, branch: str, start: str, parent: str = "", run_dir: str = "") -> None:
    """Put *branch* at *start* in *repo*'s repository without a checkout, and record the cut when it is new."""
    main = main_folder(repo)
    fresh = not has_branch(main, branch)
    try:
        ensure_branch(main, branch, start)
        if fresh:
            record_cut(main, branch, parent, _sha(main, branch), run_dir)
    except RuntimeError as exc:
        raise WorkflowFailed(f"cannot cut {branch} in {repo.name}: {exc}") from exc


def _cut_book(logger: logging.Logger, branch: str, parent: str, run_dir: str) -> None:
    """Put the book branch in the artifacts repository at the parent's book branch when it has one, else at the artifacts trunk."""
    top = core_config.artifacts_toplevel()
    if top is None:
        return
    start = parent if parent and has_branch(top, parent) else resolve_trunk(top)
    _cut(top, branch, start, parent if start == parent else "", run_dir)
    logger.info("the book's %s starts at %s of %s", branch, start, top.name)


def repo_folders(repo_dir: str, workspace: str) -> list[Path]:
    """The main folder of every repository a run branch may live in: the repo, its workspace members and the book."""
    members = [main_folder(Path(info["path"])) for info in resolve_workspace(workspace, repo_dir).values()]
    top = core_config.artifacts_toplevel()
    found = [main_folder(find_repo_root(repo_dir)), *members, *([top] if top is not None else [])]
    return list(dict.fromkeys(found))


def _install_checkout(logger: logging.Logger, tree: Path) -> None:
    """Run the install the operator's checkout had in a fresh worktree, so the files it generates are there before the story's first snapshot."""
    if not (tree / "agents.yml").is_file():
        return
    try:
        done = run_tool(["farrier", "install", "--repo", str(tree)], tree)
    except OSError as exc:
        logger.warning("farrier did not run in %s: %s", tree, exc)
        return
    if done.returncode != 0:
        logger.warning("farrier install failed in %s: %s", tree, (done.stderr or done.stdout).strip())


def _place(main: Path, branch: str, parent: str, trunk: str, default: str, run_dir: str) -> bool:
    """Make the branch exist in *main*'s repository: from origin when only origin has it, else cut from the parent's pull request head or *default*. Whether it existed before."""
    if has_branch(main, branch) or stacking.adopt(main, branch, trunk, run_dir):
        return True
    start = stacking.cut_start(main, parent, trunk) if parent else default
    _cut(main, branch, start, parent, run_dir)
    return False


@blueprint.node
def open_story(
    logger: logging.Logger,
    story: str = "",
    repo_dir: str = "",
    workspace: str = "",
    base_branch: str = "",
    branch: str = "",
    run_dir: str = "",
) -> StoryCheckout:
    """Cut the run's branch and open its worktree beside the operator's checkout, which stays where it is."""
    docs_root = find_docs_root(repo_dir)
    repo = find_repo_root(repo_dir)
    main = main_folder(repo)
    if not branch:
        facade = Ostler(docs_root)
        _, found = resolve_story(facade, story)
        branch = facade.branch(found.eid)
    requested = base_branch.strip()
    parent = stacking.recorded_parent(repo_folders(repo_dir, workspace), branch) or requested
    base = requested or _resolve_base(logger, main)
    if is_artifacts_repo(main):
        if current_branch(main) == branch:
            logger.info("%s has %s checked out", main, branch)
            return StoryCheckout(base_branch=base, story_branch=branch, held=str(main))
        _cut_book(logger, branch, parent, run_dir)
        try:
            book_tree = book_branch.open_book_branch(repo, branch)
        except core_config.ConfigError as exc:
            raise WorkflowFailed(f"cannot open {branch} in {main.name}: {exc}") from exc
        logger.info("%s works in %s", branch, book_tree)
        files = relaunching.book_relaunch(logger, branch, resolve_trunk)
        if files:
            return StoryCheckout(
                base_branch=base,
                story_branch=branch,
                worktree=str(book_tree),
                parked=relaunching.conflict_question(branch, main.name, files),
            )
        return StoryCheckout(base_branch=base, story_branch=branch, worktree=str(book_tree))

    trunk = resolve_trunk(main)
    default = base if branch_exists(main, base) else trunk
    existed = _place(main, branch, parent, trunk, default, run_dir)
    _cut_book(logger, branch, parent, run_dir)
    prune_worktrees(main)
    stray = stray_folder(main, branch)
    if stray is not None:
        return StoryCheckout(base_branch=base, story_branch=branch, parked=relaunching.stray_question(stray))
    try:
        tree = ensure_worktree(main, branch)
    except BranchHeld as held:
        logger.info("%s has %s checked out", held.checkout, branch)
        return StoryCheckout(base_branch=base, story_branch=branch, held=str(held.checkout))
    except RuntimeError as exc:
        raise WorkflowFailed(f"cannot open a worktree of {branch} in {main.name}: {exc}") from exc
    _install_checkout(logger, tree)
    book_branch.open_book_branch(tree, branch)
    files = relaunching.relaunch_code(logger, main, branch, trunk) if existed else []
    parked = relaunching.conflict_question(branch, main.name, files) if files else ""
    if not parked:
        book_files = relaunching.book_relaunch(logger, branch, resolve_trunk)
        parked = relaunching.conflict_question(branch, "the book", book_files) if book_files else ""
    logger.info("%s works in %s", branch, tree)
    return StoryCheckout(base_branch=base, story_branch=branch, worktree=str(tree), parked=parked)


@blueprint.node
def branch_code_repos(
    logger: logging.Logger,
    spec_dir: str = "",
    branch: str = "",
    repo_dir: str = "",
    workspace: str = "",
    plan: dict[str, Any] | None = None,
    base_branch: str = "",
    run_dir: str = "",
) -> BranchOutcome:
    """Open a worktree of the run's branch in every code repo the plan names, cutting it where the repo lacks it."""
    docs_root = find_docs_root(repo_dir)
    repos = resolve_workspace(workspace, repo_dir)
    plan_ctx, _ = plan_context(plan, spec_dir, docs_root, repos, logger)

    requested = base_branch.strip()
    parent = stacking.recorded_parent(repo_folders(repo_dir, workspace), branch) or requested
    branched: list[str] = []
    already: list[str] = []
    held: list[str] = []
    parked: list[str] = []
    for repo_name in get_affected_repos(plan_ctx, repos):
        repo_path = Path(repos[repo_name]["path"])
        if repo_path == docs_root:
            continue
        if current_branch(repo_path) == branch:
            already.append(repo_name)
            continue
        main = main_folder(repo_path)
        trunk = _repo_trunk(repo_path, repo_name, repos)
        existed = _place(main, branch, parent, trunk, "HEAD", run_dir)
        prune_worktrees(main)
        stray = stray_folder(main, branch)
        if stray is not None:
            parked.append(relaunching.stray_question(stray))
            continue
        try:
            tree = ensure_worktree(main, branch)
        except BranchHeld as exc:
            held.append(str(exc.checkout))
            continue
        except RuntimeError as exc:
            raise WorkflowFailed(f"cannot open a worktree of {branch} in {repo_name}: {exc}") from exc
        files = relaunching.relaunch_code(logger, main, branch, trunk) if existed else []
        if files:
            parked.append(relaunching.conflict_question(branch, repo_name, files))
            continue
        logger.info("%s: %s works in %s", repo_name, branch, tree)
        branched.append(repo_name)

    return BranchOutcome(branched=branched, already_on_branch=already, held=held, parked=parked)


def _candidate_mains(repo_dir: str, workspace: str) -> list[Path]:
    mains: list[Path] = []
    root = find_repo_root(repo_dir)
    if core_config.in_git_repository(root):
        mains.append(main_folder(root))
    top = core_config.artifacts_toplevel()
    if top is not None:
        mains.append(top)
    if workspace:
        try:
            members = [
                main_folder(member.path.resolve())
                for member in core_config.resolve_workspace(workspace)
            ]
        except core_config.ConfigError:
            members = []
    else:
        members = [main_folder(path) for path in core_config.workspace_members().values()]
    mains.extend(members)
    return list(dict.fromkeys(mains))


@blueprint.node
def resolve_story_worktree(
    logger: logging.Logger,
    story_id: str = "",
    repo_dir: str = "",
    workspace: str = "",
) -> ActiveWorktree:
    """Keep any linked worktree the run launched from; else select an active story worktree if one exists."""
    root = find_repo_root(repo_dir)
    if core_config.in_git_repository(root):
        main = main_folder(root)
        if root != main:
            branch = current_branch(root) or ""
            logger.info("QA stays in linked worktree %s (branch %s)", root, branch or "detached")
            return ActiveWorktree(worktree="", branch=branch)

    if not story_id:
        return ActiveWorktree()

    docs_root = find_docs_root(repo_dir)
    facade = Ostler(docs_root)
    try:
        branch = facade.branch(story_id)
    except (OSError, ValueError, RuntimeError):
        return ActiveWorktree()

    top = core_config.artifacts_toplevel()
    for candidate in _candidate_mains(repo_dir, workspace):
        found = core_config.checkout_on(candidate, branch)
        if found != candidate and current_branch(found) == branch:
            target = (
                found / core_config.artifacts_subpath()
                if top is not None and candidate == top
                else found
            )
            logger.info("QA bound to active worktree %s (branch %s)", target, branch)
            return ActiveWorktree(worktree=str(target), branch=branch)

    active = current_branch(root) if core_config.in_git_repository(root) else None
    logger.info(
        "no active worktree for %s; QA runs on currently checked-out folders (launch branch %s)",
        branch,
        active or "unknown",
    )
    return ActiveWorktree(worktree="", branch=active or "")


__all__ = [
    "book_worktree",
    "branch_code_repos",
    "held_question",
    "is_artifacts_repo",
    "land_book",
    "repo_folders",
    "resolve_trunk",
    "run_branch",
    "stack_start_ref",
    "open_story",
    "resolve_story_worktree",
]
