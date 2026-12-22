"""The story spine: resolve a story handle to its id and paths, resolve the workspace, stamp the specs, state the fixtures."""
from __future__ import annotations

import logging
from pathlib import Path

from ostler import Ostler, markdown, path as okf_path, registry
from ostler.model import Epic, Story, read_doc
from workhorse.pyflow import Workflow, WorkflowFailed
from workhorse_workflows.kit import commit_paths, find_book_root, find_docs_root
from workhorse_workflows.kit.paths import ostler_for
from workhorse_workflows.coder.run_branch import commit
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.work_item.value import (
    FixturesSynced,
    SpecsStamped,
    StoryPaths,
    WorkspaceDirs,
)
from workhorse_workflows.kit import resolve_workspace
from workhorse_workflows.coder.qa.value import StoryCriteria


DRY_RUN_SLUG = "dry-run-story"
DRY_RUN_EPIC = "dry-run-epic"
_DIR = f"/dry-run/docs/epics/{DRY_RUN_EPIC}/stories/{DRY_RUN_SLUG}"


def resolve_story(facade: Ostler, ref: str) -> tuple[Epic, Story]:
    """The story a launch handle names: its id, or the slug a worklist or fix seed carries."""
    try:
        found = facade.graph.find_story(ref) or facade.graph.story_by_slug(ref)
        if found is None:
            raise WorkflowFailed(facade.graph.no_story(ref))
        if not found[1].eid:
            raise WorkflowFailed(facade.graph.no_story(found[1].slug))
    except (OSError, ValueError, RuntimeError) as exc:
        raise WorkflowFailed(str(exc)) from exc
    return found


def _spec_dir(facade: Ostler, story_id: str) -> Path:
    """Where this story's specs live (absolute, outside the repo by default), through ostler."""
    try:
        return Path(facade.spec_path(story_id))
    except ValueError as exc:
        raise WorkflowFailed(str(exc)) from exc


def _guard_authored(epic: Epic, story: Story, logger: logging.Logger) -> None:
    """Fail the run if the resolved story is unauthored."""
    del logger
    if story.authored:
        return
    detail = (
        "story.md is missing"
        if story.story_md is None
        else "story.md is still a bare scaffold — " + ", ".join(story.unwritten_detail)
    )
    raise WorkflowFailed(
        f"story '{story.slug}' is not authored ({detail}); refusing to plan against it. "
        f"Run the author workflow for epic '{epic.name}' first."
    )


@blueprint.node
def guard_story_file(logger: logging.Logger, story: StoryPaths) -> None:
    """Fail the run when the story a lane was pointed at is not a file it can read."""
    del logger
    if not story.story_path:
        raise WorkflowFailed(
            f"no story path for {story.story_slug or '(no slug)'!r} — the story handle did not "
            "resolve to a story file, so there is nothing to work against."
        )
    if not story.spec_dir:
        raise WorkflowFailed(
            f"no spec dir for {story.story_slug or '(no slug)'!r} — the story handle resolved to a "
            "story but to no place to keep its plan, evidence and QA report."
        )
    try:
        Path(story.story_path).read_text(encoding="utf-8")
    except OSError as exc:
        raise WorkflowFailed(
            f"story file '{story.story_path}' is not readable ({exc.strerror or exc}); "
            "refusing to work against a story nobody wrote."
        ) from exc


def story_paths(*_args: object, **_kwargs: object) -> StoryPaths:
    """`prepare_story` — a slug that resolved, so the per-story flows have work to do."""
    return StoryPaths(
        story_path=f"{_DIR}/story.md",
        spec_dir=f"{_DIR}/spec",
        story_slug=DRY_RUN_SLUG,
        story_epic=DRY_RUN_EPIC,
        story_id=DRY_RUN_SLUG,
    )


def _services_unsaid(story_path: str, repo_dir: str) -> str:
    path = Path(story_path)
    return ostler_for(repo_dir).services_unsaid(read_doc(path).frontmatter or {}) if path.is_file() else ""


@blueprint.node(stub=story_paths)
def prepare_story(
    logger: logging.Logger,
    story: str = "",
    epic: str = "",
    repo_dir: str = "",
) -> StoryPaths:
    """Resolve a story handle (id or slug) and epic to the canonical absolute paths every flow uses."""
    if not story:
        logger.info("no story handle — nothing to resolve")
        return StoryPaths()

    docs_root = find_docs_root(repo_dir)
    facade = Ostler(docs_root)
    found_epic, found = resolve_story(facade, story)
    slug = found.slug
    story_id = found.eid
    epic = epic or found_epic.name
    _guard_authored(found_epic, found, logger)

    spec_dir = str(_spec_dir(facade, story_id).resolve())

    try:
        story_path_rel = facade.story_path(story_id)
    except (OSError, ValueError, RuntimeError):
        story_path_rel = ""
    story_path = str(
        (docs_root / story_path_rel).resolve() if story_path_rel
        else okf_path.story_dir_in(docs_root, epic, slug) / "story.md"
    )

    return StoryPaths(
        story_path=story_path,
        spec_dir=spec_dir,
        story_slug=slug,
        story_epic=epic,
        story_id=story_id,
        story_services=list(found.services),
        services_unsaid=_services_unsaid(story_path, repo_dir),
    )


@blueprint.node(aliases=("resolve_ci_workspace",))
def resolve_workspace_dirs(
    logger: logging.Logger, repo_dir: str = "", workspace: str = ""
) -> WorkspaceDirs:
    """Every directory this run's agent turns may read: the workspace repos plus the docs."""
    docs_root = find_docs_root(repo_dir)
    repos = resolve_workspace(workspace, repo_dir)
    dirs = [r["path"] for r in repos.values() if Path(r["path"]).is_dir()]
    book_root = find_book_root(repo_dir)
    for root in dict.fromkeys([docs_root, book_root]):
        if str(root) not in dirs:
            dirs = [str(root), *dirs]
    logger.info("resolved %d workspace dir(s)", len(dirs))
    return WorkspaceDirs(dirs=dirs)


def workspace_dirs(flow: Workflow) -> list[str]:
    """Every directory this run's agent turns may read, off the recorded `setup` output."""
    return list(flow.output(resolve_workspace_dirs).dirs)


@blueprint.node
def stamp_specs(
    logger: logging.Logger, story_id: str = "", repo_dir: str = ""
) -> SpecsStamped:
    """Give every spec doc in the story's spec dir an OKF `type`, or fail the run."""
    if not story_id:
        logger.info("no story id — nothing to stamp")
        return SpecsStamped()

    docs_root = find_docs_root(repo_dir)
    facade = Ostler(docs_root)
    spec_dir = _spec_dir(facade, story_id)
    if not spec_dir.is_dir():
        logger.info("no spec dir at %s — nothing to stamp", spec_dir)
        return SpecsStamped()

    stamped = 0
    for path in sorted(spec_dir.glob("*.md")):
        res = facade.create_spec(story_id, path.name)
        if not res.ok:
            logger.info("skipped %s: %s", path.name, res.message)
            continue
        if res.message.startswith("stamped"):
            logger.info("%s", res.message)
            stamped += 1

    untyped = [
        p.name
        for p in sorted(spec_dir.glob("*.md"))
        if p.name not in registry.RESERVED_FILES
        and not registry.type_of(markdown.split(p.read_text(encoding="utf-8")).frontmatter)
    ]
    if untyped:
        raise WorkflowFailed("still untyped after stamping: " + ", ".join(untyped))

    logger.info("stamped %d doc(s) in %s", stamped, story_id)
    return SpecsStamped(stamped=stamped)


@blueprint.node
def sync_story_fixtures(
    logger: logging.Logger, story_id: str = "", repo_dir: str = ""
) -> FixturesSynced:
    """State under the story's `## Fixtures` the fixtures its `qa_plan.py` uses, and commit it."""
    if not story_id:
        return FixturesSynced()
    facade = Ostler(find_docs_root(repo_dir))
    found = facade.graph.find_story(story_id)
    res = facade.sync_story_fixtures(story_id)
    if not res.ok:
        raise WorkflowFailed(res.message)
    logger.info("%s", res.message)
    if not res.paths:
        return FixturesSynced()
    story_md = res.paths[0].resolve()
    root = next((d for d in story_md.parents if (d / ".git").exists()), None)
    if root is None:
        logger.info("%s is in no git checkout — leaving it uncommitted", story_md)
        return FixturesSynced(changed=True)
    rels = [str(p.resolve().relative_to(root)) for p in res.paths]
    slug = found[1].slug if found else story_id
    message = commit.message(
        "docs",
        commit.scope_of(root),
        f"state the fixtures the {slug} qa plan uses",
        story=story_id,
    )
    commit_paths(root, message, *rels, verify=False)
    return FixturesSynced(changed=True)


CRITERIA_SECTIONS = ("Acceptance Criteria",)


def criteria_texts(story_text: str, sections: tuple[str, ...] = CRITERIA_SECTIONS) -> list[str]:
    """The top-level list items under each of the story's criteria sections, in order."""
    split = markdown.split(story_text)
    texts: list[str] = []
    for title in sections:
        section = split.find_section(title)
        if section is None:
            continue
        for part in section.walk():
            texts.extend(" ".join(bullet.text.split()) for bullet in part.bullets)
    return texts


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _story_file(story_path: str, repo_dir: str) -> Path:
    story = Path(story_path)
    if not story.is_absolute():
        story = find_docs_root(repo_dir) / story
    return story


@blueprint.node
def story_criteria(
    logger: logging.Logger,
    story_path: str = "",
    repo_dir: str = "",
) -> StoryCriteria:
    """The story's acceptance criteria, as the end review numbers them."""
    criteria = criteria_texts(_read(_story_file(story_path, repo_dir)))
    logger.info("the story lists %d acceptance criteria", len(criteria))
    return StoryCriteria(criteria=criteria)


__all__ = [
    "guard_story_file",
    "prepare_story",
    "resolve_story",
    "resolve_workspace_dirs",
    "stamp_specs",
    "sync_story_fixtures",
    "workspace_dirs",
    "criteria_texts",
    "story_criteria",
    "story_paths",
    "DRY_RUN_EPIC",
    "DRY_RUN_SLUG",
]
