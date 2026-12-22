"""The main graph's launch: which stories a run files on its own worklist."""
from __future__ import annotations

import logging
from pathlib import Path

from ostler import Ostler
from ostler.milestones import MilestoneSelectionError
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.kit.paths import ostler_for
from workhorse_workflows.coder.work_item import work
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.work_item.story import DRY_RUN_EPIC, DRY_RUN_SLUG
from workhorse_workflows.coder.launch.value import LaunchEntry, LaunchSet, RunScope


@blueprint.node
def begin_run(logger: logging.Logger, run_dir: str = "") -> RunScope:
    """Drop the worklist and answer log a previous run left in this run dir."""
    if not run_dir:
        return RunScope()
    path = Path(run_dir)
    cleared = []
    for name in (work.WORKLIST_FILE, work.ANSWER_LOG):
        stale = path / name
        if stale.exists():
            stale.unlink()
            cleared.append(name)
    if cleared:
        logger.info("cleared %s left by a previous run in this run dir", ", ".join(cleared))
    return RunScope(cleared=cleared)


def launch_milestone(repo_dir: str, name: str = "", base_branch: str = "") -> str:
    """The authored milestone this run delivers, refused while one it depends on still has work that the base branch does not carry."""
    facade = ostler_for(repo_dir)
    try:
        chosen = facade.select_milestone("authored", name)
    except MilestoneSelectionError as exc:
        raise WorkflowFailed(f"coder found no milestone to build: {exc}") from exc
    waiting = [
        dep
        for dep in facade.open_milestone_dependencies(chosen.name)
        if not (base_branch and facade.graph.milestone_by_name(dep) and facade.branch(dep) == base_branch)
    ]
    if waiting:
        raise WorkflowFailed(
            f"milestone {chosen.name} depends on {', '.join(waiting)}, which still has work to deliver. "
            "Finish it first, or stack this run on its branch with --base-branch."
        )
    return chosen.name


def _milestone_epics(facade: Ostler, name: str) -> list[str]:
    """The epics milestone *name* lists, in its own order."""
    milestone = facade.graph.milestone_by_name(name)
    epics = milestone.epics if milestone is not None else []
    if not epics:
        raise WorkflowFailed(f"milestone {name} lists no epic")
    unknown = [epic for epic in epics if facade.graph.epic_by_ref(epic) is None]
    if unknown:
        raise WorkflowFailed(f"milestone {name} lists an epic the book does not hold: " + ", ".join(unknown))
    return epics


def _open_entries(facade: Ostler, epic: str) -> list[dict]:
    try:
        return facade.open_stories(epic)
    except ValueError as exc:
        raise WorkflowFailed(f"epic {epic!r} cannot be launched: {exc}") from exc


def refuse_contradiction(mode: str, milestone: str = "", epic: str = "", story: str = "") -> None:
    """Refuse a launch that names something else than the one thing its mode works, or nothing where the mode needs a name."""
    named = {"milestone": milestone.strip(), "epic": epic.strip(), "story": story.strip()}
    if mode not in named:
        raise WorkflowFailed(f"mode={mode!r} is none of: {', '.join(named)}")
    for grain, name in named.items():
        if name and grain != mode:
            raise WorkflowFailed(f"mode={mode!r} works one {mode}: drop {grain}={name!r} or set mode={grain!r}")
    if mode != "milestone" and not named[mode]:
        raise WorkflowFailed(f"mode={mode!r} requires the name of one {mode}")


def launch_set(*_args: object, **_kwargs: object) -> LaunchSet:
    """`resolve_launch` — one story to work, so the dry run walks the whole item path."""
    return LaunchSet(entries=[LaunchEntry(slug=DRY_RUN_SLUG, id=DRY_RUN_SLUG, epic=DRY_RUN_EPIC)])


@blueprint.node(stub=launch_set)
def resolve_launch(
    logger: logging.Logger,
    milestone: str = "",
    epic: str = "",
    story: str = "",
    repo_dir: str = "",
) -> LaunchSet:
    """Every open story of the milestone, epic or story this launch names, in order, or a launch error before any turn runs."""
    facade = ostler_for(repo_dir)
    if story:
        entry = facade.story(story)
        if entry is None:
            slugged = facade.graph.story_by_slug(story)
            if slugged is not None and slugged[1].eid:
                entry = facade.story(slugged[1].eid)
        if entry is None:
            raise WorkflowFailed(f"no story {story!r} in the book at {facade.graph.root}")
        logger.info("launch: story %s of epic %s", entry["slug"], entry["epic"])
        return LaunchSet(
            entries=[LaunchEntry(slug=entry["slug"], id=entry["id"] or "", epic=entry["epic"])],
        )
    epics = _milestone_epics(facade, milestone) if milestone else [epic]
    found = [(name, entry) for name in epics for entry in _open_entries(facade, name)]
    logger.info("launch: %d open stories across %d epics", len(found), len(epics))
    return LaunchSet(
        entries=[
            LaunchEntry(slug=entry["slug"], id=entry["id"] or "", epic=name)
            for name, entry in found
        ],
    )


__all__ = ["begin_run", "launch_milestone", "refuse_contradiction", "resolve_launch", "launch_set"]
