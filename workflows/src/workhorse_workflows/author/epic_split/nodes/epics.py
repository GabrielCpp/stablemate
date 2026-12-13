"""Deterministic intake and output validation for epic splitting."""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from ostler import Ostler, markdown, registry
from ostler.model import read_doc
from workhorse_workflows.author.epic_split.nodes._blueprint import blueprint
from workhorse_workflows.author.epic_split.schemas import EpicSplitContext, EpicSplitValidation
from workhorse_workflows.author.shared import paths
from workhorse_workflows.author.shared.paths import agents_repo_root
from workhorse_workflows.author.shared.nodes.config import approved_milestone_path, pm_ledger_path
from workhorse_workflows.kit.paths import milestone_key, ostler_for


def _fingerprints(okf: Ostler) -> dict[str, str]:
    return {
        epic.name: hashlib.sha256(epic.epic_md.read_bytes()).hexdigest()
        for epic in okf.graph.epics
        if epic.epic_md is not None
    }


def _milestone_fingerprints(okf: Ostler) -> dict[str, str]:
    return {
        milestone_key(milestone.path): hashlib.sha256(
            milestone.path.read_bytes()
        ).hexdigest()
        for milestone in okf.graph.milestones
    }


def _seed_ids(okf: Ostler) -> dict[str, list[str]]:
    return {epic.name: [seed.id for seed in epic.seeds] for epic in okf.graph.epics}


def _story_slugs(okf: Ostler) -> dict[str, list[str]]:
    return {epic.name: [story.slug for story in epic.stories] for epic in okf.graph.epics}


def _skeleton_error(path: Path) -> str:
    document = markdown.split(path.read_text(encoding="utf-8"))
    lines = [line.rstrip() for line in document.body.splitlines()]
    while lines and not lines[0].strip():
        lines.pop(0)
    if lines and lines[0].startswith("# "):
        lines.pop(0)
    remainder = [line for line in lines if line.strip()]
    if remainder != ["## Seeds", "## Stories"]:
        return f"new epic '{path.parent.name}' contains authored prose or non-skeleton sections"
    return ""


def _journey_count(milestone_md: Path) -> int:
    journeys = read_doc(milestone_md).find_section(registry.MILESTONE_JOURNEYS_HEADING)
    return 0 if journeys is None else len(journeys.children)


def _thin_split_error(epics: int, journeys: int) -> str:
    if epics < 2 or journeys >= 2 * epics:
        return ""
    return (
        f"the split cuts {epics} epics from {journeys} user journey(s): a journey is a part of an epic, "
        "never an epic, so each epic of a split holds at least two; merge the epics into "
        f"{max(1, journeys // 2)} and list the result with `ostler milestone epics`"
    )


@blueprint.node
def prepare_epic_split(
    logger: logging.Logger,
    repo_dir: str = "",
) -> EpicSplitContext:
    """Require the one ready approved milestone and snapshot content."""
    root = agents_repo_root(repo_dir)
    approved_milestone_path(repo_dir)
    okf = ostler_for(repo_dir)
    milestone = okf.approved_milestone()
    logger.info("prepared milestone %s for epic splitting", milestone.name)
    return EpicSplitContext(
        repo_root=str(root),
        epics_dir=paths.epics_dir(root),
        milestone_path=milestone_key(milestone.path),
        existing_epics=[epic.name for epic in okf.graph.epics],
        milestone_fingerprints=_milestone_fingerprints(okf),
        epic_fingerprints=_fingerprints(okf),
        seed_ids=_seed_ids(okf),
        story_slugs=_story_slugs(okf),
        pm_ledger=pm_ledger_path(milestone.path.parent.resolve()),
    )


@blueprint.node
def validate_epic_split(
    logger: logging.Logger,
    context: EpicSplitContext,
    repo_dir: str = "",
) -> EpicSplitValidation:
    """Validate an ordered, non-empty epic list without accepting prose, seeds, or stories."""
    okf = ostler_for(repo_dir)
    matches = [
        m for m in okf.graph.milestones
        if milestone_key(m.path) == context.milestone_path
    ]
    errors: list[str] = []
    ordered: list[str] = []
    if len(matches) != 1:
        errors.append(f"milestone '{context.milestone_path}' no longer exists")
    else:
        milestone = matches[0]
        ordered = [str(epic).strip() for epic in milestone.epics if str(epic).strip()]
        if not ordered:
            errors.append("the milestone must contain a non-empty ordered epic list")
        if len(set(ordered)) != len(ordered):
            errors.append("the milestone epic list contains duplicates")
        thin = _thin_split_error(len(ordered), _journey_count(milestone.path))
        if thin:
            errors.append(thin)
        for ref in milestone.epic_refs:
            epic = okf.graph.epic_by_ref(ref)
            if epic is None:
                errors.append(f"milestone epic '{ref}' has no epic skeleton")
            elif ref != epic.eid:
                errors.append(
                    f"milestone epic '{ref}' is listed by name; list it by its id {epic.eid} "
                    f"with `ostler milestone epics {milestone.name} <epic-id>...`"
                )

    current_seeds = _seed_ids(okf)
    current_stories = _story_slugs(okf)
    for epic, seeds in context.seed_ids.items():
        if current_seeds.get(epic) != seeds:
            errors.append(f"the epic-split flow must not create, remove, or edit seeds in '{epic}'")
    for epic, stories in context.story_slugs.items():
        if current_stories.get(epic) != stories:
            errors.append(
                f"the epic-split flow must not create, remove, or edit stories in '{epic}'"
            )
    current_fingerprints = _fingerprints(okf)
    current_milestones = _milestone_fingerprints(okf)
    if set(current_milestones) != set(context.milestone_fingerprints):
        errors.append("the epic-split flow must not create or remove milestone documents")
    for path, fingerprint in context.milestone_fingerprints.items():
        if path == context.milestone_path:
            continue
        if current_milestones.get(path) != fingerprint:
            errors.append(f"the epic-split flow must not edit unrelated milestone '{path}'")
    for epic, fingerprint in context.epic_fingerprints.items():
        if current_fingerprints.get(epic) != fingerprint:
            errors.append(f"the epic-split flow must not edit existing epic '{epic}'")
    for epic in okf.graph.epics:
        if epic.name in context.existing_epics or epic.epic_md is None:
            continue
        if current_seeds.get(epic.name):
            errors.append(f"new epic '{epic.name}' must not contain seeds")
        if current_stories.get(epic.name):
            errors.append(f"new epic '{epic.name}' must not contain stories")
        error = _skeleton_error(epic.epic_md)
        if error:
            errors.append(error)

    logger.info("epic split validation: %d error(s)", len(errors))
    return EpicSplitValidation(
        ok=not errors,
        milestone_path=milestone_key(matches[0].path) if len(matches) == 1 else "",
        ordered_epics=ordered,
        errors="\n".join(errors),
    )


__all__ = ["prepare_epic_split", "validate_epic_split"]
