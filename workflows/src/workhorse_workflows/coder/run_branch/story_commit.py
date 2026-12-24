"""The clean-tree check, the commit that records a passed story, and its stamp."""
from __future__ import annotations

import logging
from pathlib import Path

from ostler import registry
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.kit.worktrees import main_folder
from workhorse_workflows.coder.run_branch import commit
from workhorse_workflows.coder.work_item import story_folder, story_status
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.dev.plan import get_affected_repos, load_plan_context
from workhorse_workflows.coder.run_branch.value import (
    StoryCommitted,
    StoryStamped,
    WorktreeCleanliness,
)
from workhorse_workflows.coder.run_branch.leftover import not_product_roots, untouched_since
from workhorse_workflows.kit.book_files import left_behind, left_behind_refusal, outside_paths, uncommitted_book_files
from workhorse_workflows.kit import (
    GitError,
    commit_paths,
    find_book_package,
    find_book_root,
    find_docs_root,
    find_repo_root,
    open_repo,
    resolve_workspace,
)

DONE_STATUS = "QA passed"


def _stamp_status(
    logger: logging.Logger, root: Path, epic: str, slug: str, story_id: str, story_path: str, status: str
) -> tuple[bool, bool]:
    """Record `status` on the story and commit just that change."""
    before = story_status.current(root, slug, epic=epic, story_path=story_path)
    written = story_status.mark(
        root, story_id, status, epic=epic, slug=slug, story_path=story_path, logger=logger
    )
    if not written:
        logger.warning(
            "status '%s' NOT recorded for %s — it will be re-selected on the next loop",
            status,
            slug,
        )
        return False, False
    prior = before.strip()
    superseded = bool(prior) and prior not in (registry.DEFAULT_STORY_STATUS, DONE_STATUS)

    gate = story_folder.story_context_path(
        str(story_status.resolve_story_path(root, epic, slug, story_path))
    )
    specs: list[str] = []
    for path in [*written, *([gate] if gate.is_file() else [])]:
        try:
            rel = str(path.resolve().relative_to(root.resolve()))
        except ValueError:
            logger.info("status file %s is outside %s — not committing it here", path, root)
            continue
        if rel not in specs:
            specs.append(rel)
    stamp = commit.message(
        "docs",
        commit.scope_of(root),
        f"mark {slug} {status}",
        story=story_id or slug,
    )
    if specs and commit_paths(root, stamp, *specs, verify=False):
        logger.info("recorded %s for %s", status, slug)
    return True, superseded


def _commit_roots(
    logger: logging.Logger,
    root: Path,
    spec_dir: str,
    workspace: str,
    repo_dir: str,
    roots: list[str] | None,
) -> list[tuple[str, Path]]:
    """Which checkouts this story's commit covers — the caller's list, or the plan's."""
    if roots:
        return [(main_folder(Path(p)).name, Path(p)) for p in roots]
    return _affected_roots(logger, root, spec_dir, workspace, repo_dir)


def _affected_roots(
    logger: logging.Logger, root: Path, spec_dir: str, workspace: str, repo_dir: str
) -> list[tuple[str, Path]]:
    """The repos this story's plan says it touched, as `(package name, checkout)` pairs."""
    repos = resolve_workspace(workspace, repo_dir)
    plan_ctx = load_plan_context(root, spec_dir, logger)
    affected = get_affected_repos(plan_ctx, repos)
    if not affected:
        logger.info("no affected repos resolved from plan-context — falling back to the repo root")
        return [(main_folder(root).name, root)]

    found: list[tuple[str, Path]] = []
    for name in affected:
        repo_path = Path(repos.get(name, {}).get("path", ""))
        if not repo_path.is_dir():
            logger.warning("repo %s path not found: %s", name, repo_path)
            continue
        if not (repo_path / ".git").exists():
            logger.warning("repo %s is not a git repo — skipping", name)
            continue
        found.append((name, repo_path))
    return found


def uncommitted_paths(root: Path) -> list[str]:
    """Every path in *root* holding work that is not in a commit yet."""
    try:
        repo = open_repo(root)
        dirty = {item.a_path for item in repo.index.diff(None) if item.a_path}
        dirty |= set(repo.untracked_files)
        try:
            staged = repo.index.diff("HEAD")
            dirty |= {path for item in staged for path in (item.a_path, item.b_path) if path}
        except (GitError, OSError, TypeError, ValueError, KeyError):
            pass
    except (GitError, OSError, TypeError, ValueError, RuntimeError):
        return []
    return sorted(dirty)


def _leftovers(
    logger: logging.Logger,
    spec_dir: str,
    preexisting: list[str] | None,
    repo_dir: str,
    workspace: str,
    roots: list[str] | None,
) -> tuple[list[tuple[str, Path, str]], list[str]]:
    """Every uncommitted path this story owns as `(repo name, checkout, path)`, and the repo names covered."""
    root = find_repo_root(repo_dir)
    snapshot = tuple(preexisting or ())
    found: list[tuple[str, Path, str]] = []
    names: list[str] = []
    for name, repo_path in _commit_roots(logger, root, spec_dir, workspace, repo_dir, roots):
        names.append(name)
        excused = untouched_since(repo_path, snapshot)
        found.extend(
            (name, repo_path, rel)
            for rel in uncommitted_paths(repo_path)
            if rel not in excused and not story_folder.is_gate_context(rel)
        )
    return found, names


@blueprint.node
def check_repos_clean(
    logger: logging.Logger,
    story_slug: str = "",
    spec_dir: str = "",
    preexisting: list[str] | None = None,
    repo_dir: str = "",
    workspace: str = "",
    roots: list[str] | None = None,
    skip_artifacts: bool = False,
) -> WorktreeCleanliness:
    """Did the agent commit its own work in every repo the story touched? With *skip_artifacts*, the artifacts dir does not count, because workflow lanes write there."""
    found, names = _leftovers(logger, spec_dir, preexisting, repo_dir, workspace, roots)
    if skip_artifacts:
        excluded = not_product_roots(repo_dir)
        kept = [
            item
            for item in found
            if not any((item[1] / item[2]).resolve().is_relative_to(root) for root in excluded)
        ]
        if len(kept) < len(found):
            logger.info(
                "left %d artifacts-dir path(s) out of the clean check", len(found) - len(kept)
            )
        found = kept
    dirty = [f"{name}:{rel}" for name, _, rel in found]

    slug = story_slug or "story"
    if dirty:
        logger.info(
            "%s left %d uncommitted path(s) behind: %s",
            slug, len(dirty), ", ".join(dirty[:10]) + (" …" if len(dirty) > 10 else ""),
        )
    else:
        logger.info("%s left nothing uncommitted in %s", slug, ", ".join(names) or "the repo root")
    return WorktreeCleanliness(clean=not dirty, dirty=dirty, repos=names)


@blueprint.node
def commit_leftovers(
    logger: logging.Logger,
    epic: str = "",
    story_slug: str = "",
    spec_dir: str = "",
    dirty: list[str] | None = None,
    repo_dir: str = "",
    workspace: str = "",
    story_id: str = "",
) -> StoryCommitted:
    """Commit exactly the paths a passed story left uncommitted, and nothing else in the tree."""
    slug = story_slug or "story"
    root = find_repo_root(repo_dir)
    committed = False
    for name, repo_path in _affected_roots(logger, root, spec_dir, workspace, repo_dir):
        prefix = f"{name}:"
        keyed = [key[len(prefix):] for key in dirty or [] if key.startswith(prefix)]
        generated = [rel for rel in keyed if story_folder.is_tool_output(rel)]
        if generated:
            logger.info(
                "left %d tool-generated path(s) in %s out of the commit: %s",
                len(generated), name, ", ".join(generated[:10]),
            )
        rels = [rel for rel in keyed if rel not in generated]
        if not rels:
            continue
        kind = "docs" if all(rel.endswith(".md") for rel in rels) else "fix"
        message = commit.message(
            kind,
            commit.scope(name),
            f"commit what {slug} left uncommitted",
            story=story_id or slug,
        )
        try:
            landed = commit_paths(repo_path, message, *rels, verify=False)
        except GitError as exc:
            raise WorkflowFailed(
                f"git refused the commit for {slug} in {repo_path}: {exc}"
            ) from exc
        if landed:
            logger.info("committed %d leftover path(s) in %s", len(rels), name)
        committed = committed or landed
    return StoryCommitted(committed=committed)


@blueprint.node
def commit_book_delta(
    logger: logging.Logger,
    epic: str = "",
    story_slug: str = "",
    spec_dir: str = "",
    preexisting: list[str] | None = None,
    repo_dir: str = "",
    story_id: str = "",
    book_services: list[str] | None = None,
) -> StoryCommitted:
    """Commit the book files the spec pass left uncommitted, so an owner's clean-repo check never counts the book as its leftovers. A service's book is committed by its book folder."""
    slug = story_slug or "story"
    root = find_book_root(repo_dir)
    package = find_book_package(repo_dir)
    modules = [f"{package}.{name}" for name in book_services or []]
    imported = {path for module in modules for path in outside_paths(root, module)}
    excused = untouched_since(root, tuple(preexisting or ()))
    rels = [rel for rel in uncommitted_book_files(root, modules) if rel not in excused]
    if not rels:
        logger.info("the spec pass left no uncommitted book path for %s", slug)
        return StoryCommitted(committed=False)
    message = commit.message(
        "docs",
        commit.scope_of(find_docs_root(repo_dir)),
        f"specify {slug} in the book",
        story=story_id or slug,
    )
    try:
        landed = commit_paths(root, message, *rels, verify=False)
    except GitError as exc:
        raise WorkflowFailed(f"git refused the commit for {slug} in {root}: {exc}") from exc
    left = left_behind_refusal(left_behind(root, sorted(imported)))
    if left:
        raise WorkflowFailed(f"the spec pass book commit for {slug} in {root} is incomplete. {left}")
    if landed:
        logger.info("committed %d book path(s) the spec pass wrote in %s", len(rels), root.name)
    return StoryCommitted(committed=landed)


@blueprint.node
def stamp_story_passed(
    logger: logging.Logger,
    epic: str = "",
    story_slug: str = "",
    story_path: str = "",
    repo_dir: str = "",
    story_id: str = "",
) -> StoryStamped:
    """Record the story's passing outcome, and commit that one line."""
    slug = story_slug or "story"
    root = find_docs_root(repo_dir)
    stamped, superseded = _stamp_status(logger, root, epic, slug, story_id, story_path, DONE_STATUS)
    return StoryStamped(stamped=stamped, superseded_outcome=superseded)


@blueprint.node
def unstamp_story(
    logger: logging.Logger,
    epic: str = "",
    story_slug: str = "",
    story_path: str = "",
    repo_dir: str = "",
    story_id: str = "",
) -> StoryStamped:
    """Take the passing stamp off a story that goes back to dev, and commit that one line."""
    slug = story_slug or "story"
    root = find_docs_root(repo_dir)
    stamped, superseded = _stamp_status(
        logger, root, epic, slug, story_id, story_path, registry.DEFAULT_STORY_STATUS
    )
    return StoryStamped(stamped=stamped, superseded_outcome=superseded)


@blueprint.node
def commit_plan_record(
    logger: logging.Logger,
    epic: str = "",
    story_slug: str = "",
    spec_dir: str = "",
    repo_dir: str = "",
    story_id: str = "",
) -> StoryCommitted:
    """Commit what the run itself wrote into the spec dir: the plan projection and the spec stamps."""
    slug = story_slug or "story"
    root = find_repo_root(repo_dir)
    spec = Path(spec_dir) if Path(spec_dir).is_absolute() else root / spec_dir
    try:
        rel = str(spec.resolve().relative_to(root.resolve()))
    except ValueError:
        logger.info("spec dir %s is outside %s, so the run commits no plan record", spec, root)
        return StoryCommitted()
    message = commit.message(
        "docs",
        commit.scope_of(root),
        f"record the plan of {slug}",
        story=story_id or slug,
    )
    committed = bool(spec_dir) and commit_paths(root, message, rel, verify=False)
    if committed:
        logger.info("recorded the plan of %s", slug)
    return StoryCommitted(committed=committed)


__all__ = [
    "check_repos_clean",
    "commit_book_delta",
    "commit_leftovers",
    "commit_plan_record",
    "stamp_story_passed",
    "uncommitted_paths",
    "unstamp_story",
]
