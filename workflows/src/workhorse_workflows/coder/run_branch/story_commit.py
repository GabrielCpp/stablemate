"""The commit of what a subflow wrote, and the stamp of a passed story."""
from __future__ import annotations

import logging
from pathlib import Path

from ostler import crud as ostler_crud, model as ostler_model, registry
from workhorse._vendor.stablemate_core import books
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.kit.worktrees import main_folder
from workhorse_workflows.coder.run_branch import commit
from workhorse_workflows.coder.work_item import story_folder, story_status
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.dev.plan import get_affected_repos, load_plan_context
from workhorse_workflows.coder.run_branch.value import (
    StoryCommitted,
    StoryStamped,
)
from workhorse_workflows.coder.run_branch.leftover import untouched_since
from workhorse_workflows.kit import (
    GitError,
    commit_paths,
    find_book_root,
    find_docs_root,
    find_repo_root,
    open_repo,
    resolve_workspace,
)

DONE_STATUS = "QA passed"


def _stamp_root(repo_dir: str) -> tuple[Path, Path]:
    """Return `(target_root, docs_root)`: the run's book worktree when books live in the artifacts repo, else the docs root."""
    docs_root = find_docs_root(repo_dir)
    book_root = find_book_root(repo_dir)
    if books.namespaced(book_root):
        return book_root, docs_root
    return docs_root, docs_root


def _remap_story_path(
    story_path: str,
    docs_root: Path,
    target_root: Path,
    *,
    epic: str = "",
    slug: str = "",
) -> str:
    """Remap an absolute *story_path* under *docs_root* onto *target_root* so artifacts trunk is never mutated."""
    if docs_root.resolve() == target_root.resolve():
        return story_path
    if story_path:
        try:
            rel = Path(story_path).resolve().relative_to(docs_root.resolve())
        except ValueError:
            return story_path
        return str(target_root.resolve() / rel)
    if epic and slug:
        candidate = target_root.resolve() / "epics" / epic / "stories" / slug / "story.md"
        if candidate.is_file():
            return str(candidate)
    return story_path


def _mark_in_root(
    logger: logging.Logger,
    root: Path,
    docs_root: Path,
    epic: str,
    slug: str,
    story_id: str,
    story_path: str,
    status: str,
) -> list[Path]:
    """Write *status* strictly inside *root* (using `root_overrides` when *root* is an artifacts worktree)."""
    if docs_root.resolve() == root.resolve():
        return story_status.mark(root, story_id, status, epic=epic, slug=slug, story_path=story_path, logger=logger)
    epics_dir = root / "epics"
    if story_id and epics_dir.is_dir():
        try:
            graph = ostler_model.load(root, root_overrides={"epics": epics_dir})
            res = ostler_crud.set_status(graph, story_id, status)
        except (OSError, RuntimeError) as exc:
            logger.info("worktree set-status unavailable for %s (%s) — falling back to story.md", story_id, exc)
        else:
            if not res.ok:
                raise RuntimeError(res.message)
            if res.paths:
                return list(res.paths)
    story_md = Path(story_path) if story_path else epics_dir / epic / "stories" / slug / "story.md"
    if not story_md.is_file():
        logger.warning("no story.md at %s — status '%s' NOT recorded", story_md, status)
        return []
    return story_status.rewrite_status(story_md, status, logger)


def _stamp_status(
    logger: logging.Logger,
    root: Path,
    docs_root: Path,
    epic: str,
    slug: str,
    story_id: str,
    story_path: str,
    status: str,
) -> tuple[bool, bool]:
    """Record `status` on the story and commit just that change."""
    before = story_status.current(root, slug, epic=epic, story_path=story_path)
    written = _mark_in_root(logger, root, docs_root, epic, slug, story_id, story_path, status)
    if not written:
        logger.warning(
            "status '%s' NOT recorded for %s — it will be re-selected on the next loop",
            status,
            slug,
        )
        return False, False
    prior = before.strip()
    superseded = bool(prior) and prior not in (registry.DEFAULT_STORY_STATUS, DONE_STATUS)

    resolved_story = (
        Path(story_path)
        if story_path and Path(story_path).is_file()
        else story_status.resolve_story_path(root, epic, slug, story_path)
    )
    gate = story_folder.story_context_path(str(resolved_story))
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


@blueprint.node
def commit_leftovers(
    logger: logging.Logger,
    story_slug: str = "",
    spec_dir: str = "",
    preexisting: list[str] | None = None,
    repo_dir: str = "",
    workspace: str = "",
    story_id: str = "",
) -> StoryCommitted:
    """Commit what this subflow wrote, and nothing that was dirty before it started."""
    slug = story_slug or "story"
    root = find_repo_root(repo_dir)
    snapshot = tuple(preexisting or ())
    committed = False
    for name, repo_path in _affected_roots(logger, root, spec_dir, workspace, repo_dir):
        excused = untouched_since(repo_path, snapshot)
        rels = [
            rel
            for rel in uncommitted_paths(repo_path)
            if rel not in excused and not story_folder.is_gate_context(rel) and not story_folder.is_tool_output(rel)
        ]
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
            logger.info("committed %d leftover path(s) in %s: %s", len(rels), name, ", ".join(rels[:10]))
        committed = committed or landed
    return StoryCommitted(committed=committed)


@blueprint.node
def stamp_story_passed(
    logger: logging.Logger,
    epic: str = "",
    story_slug: str = "",
    story_path: str = "",
    repo_dir: str = "",
    story_id: str = "",
) -> StoryStamped:
    """Record the story's passing outcome in the run's book branch worktree, and commit that one line."""
    slug = story_slug or "story"
    root, docs_root = _stamp_root(repo_dir)
    remapped = _remap_story_path(story_path, docs_root, root, epic=epic, slug=slug)
    stamped, superseded = _stamp_status(logger, root, docs_root, epic, slug, story_id, remapped, DONE_STATUS)
    if stamped:
        from ostler import model as ostler_model, product_gc

        gc_report = product_gc.run_gc(ostler_model.load(docs_root, plans=False))
        touched = sorted({p for a in gc_report.actions for p in (a.current, a.replaced_by) if p})
        if touched:
            gc_msg = commit.message("docs", commit.scope_of(root), f"gc expired product docs after {slug}", story=story_id or slug)
            commit_paths(root, gc_msg, *touched, verify=False)
            logger.info("ostler gc processed %d expired product doc(s) after %s", len(gc_report.actions), slug)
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
    """Take the passing stamp off a story that goes back to dev in the run's book branch worktree, and commit that one line."""
    slug = story_slug or "story"
    root, docs_root = _stamp_root(repo_dir)
    remapped = _remap_story_path(story_path, docs_root, root, epic=epic, slug=slug)
    stamped, superseded = _stamp_status(
        logger, root, docs_root, epic, slug, story_id, remapped, registry.DEFAULT_STORY_STATUS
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
    "commit_leftovers",
    "commit_plan_record",
    "stamp_story_passed",
    "uncommitted_paths",
    "unstamp_story",
]
