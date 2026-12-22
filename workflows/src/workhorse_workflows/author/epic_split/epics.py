"""The epics of a milestone, read from the planning graph and named in coding order."""
from __future__ import annotations

import logging

from ostler import crud
from ostler.api import Ostler
from ostler.milestones import MilestoneSelectionError
from ostler.model import Milestone, read_doc
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.author import blueprint
from workhorse_workflows.author.epic_split.value import Epic, Epics
from workhorse_workflows.kit.paths import ostler_for

CHANGE = "Change"


def _approved(name: str, repo_dir: str) -> tuple[Ostler, Milestone]:
    okf = ostler_for(repo_dir).reload()
    try:
        return okf, okf.select_milestone("approved", name)
    except MilestoneSelectionError as exc:
        raise WorkflowFailed(str(exc)) from exc


def _read(name: str, repo_dir: str) -> Epics:
    okf, milestone = _approved(name, repo_dir)
    found: list[Epic] = []
    for ref in milestone.epics:
        epic = okf.graph.epic_by_ref(ref)
        if epic is None:
            raise WorkflowFailed(f"milestone '{milestone.name}' lists epic '{ref}', which is not on disk")
        section = read_doc(epic.epic_md).find_section(CHANGE) if epic.epic_md else None
        found.append(
            Epic(
                id=epic.eid or epic.name,
                title=epic.title,
                change=section.body.strip() if section is not None else "",
                lines=list(epic.lines),
            )
        )
    return Epics(epics=found)


@blueprint.node
def milestone_epics(logger: logging.Logger, milestone: str, repo_dir: str = "") -> Epics:
    """Read the epics the milestone lists, in coding order."""
    return _read(milestone, repo_dir)


@blueprint.node
def name_epics(logger: logging.Logger, milestone: str, order: list[str], repo_dir: str = "") -> Epics:
    """Name the epics on the milestone in coding order and read them back."""
    okf, _ = _approved(milestone, repo_dir)
    result = crud.set_milestone_epics(okf.graph, milestone, order)
    if not result.ok:
        raise WorkflowFailed(result.message)
    logger.info(result.message)
    return _read(milestone, repo_dir)


__all__ = ["milestone_epics", "name_epics"]
