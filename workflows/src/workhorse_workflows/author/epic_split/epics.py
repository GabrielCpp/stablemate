"""The epics of a milestone, read from the planning graph and named in coding order."""
from __future__ import annotations

import logging

from ostler import crud
from ostler.api import Ostler
from ostler.milestones import MilestoneSelectionError
from ostler.model import Milestone, read_doc
from ostler.select import is_done
from workhorse.pyflow import WorkflowFailed
from workhorse_workflows.author import blueprint
from workhorse_workflows.author.epic_split.value import Epic, Epics
from workhorse_workflows.author.request.request import pick_milestone
from workhorse_workflows.kit.paths import ostler_for

CHANGE = "Change"


def _milestone(name: str, repo_dir: str, *, amend: bool = False) -> tuple[Ostler, Milestone]:
    okf = ostler_for(repo_dir).reload()
    try:
        return okf, pick_milestone(okf, name, amend=amend)
    except MilestoneSelectionError as exc:
        raise WorkflowFailed(str(exc)) from exc


def _read(name: str, repo_dir: str, *, amend: bool = False) -> Epics:
    okf, milestone = _milestone(name, repo_dir, amend=amend)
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
def milestone_epics(logger: logging.Logger, milestone: str, repo_dir: str = "", amend: bool = False) -> Epics:
    """Read the epics the milestone lists, in coding order."""
    return _read(milestone, repo_dir, amend=amend)


@blueprint.node
def done_epics(logger: logging.Logger, milestone: str, repo_dir: str = "", amend: bool = False) -> list[str]:
    """List the ids of epics whose written stories are all DONE."""
    okf, found = _milestone(milestone, repo_dir, amend=amend)
    finished: list[str] = []
    for ref in found.epics:
        epic = okf.graph.epic_by_ref(ref)
        if epic is not None and epic.stories and all(is_done(s.status) for s in epic.stories):
            finished.append(epic.eid or epic.name)
    logger.info("milestone %s holds %d fully done epic(s)", found.name, len(finished))
    return finished


@blueprint.node
def name_epics(logger: logging.Logger, milestone: str, order: list[str], repo_dir: str = "", amend: bool = False) -> Epics:
    """Name the epics on the milestone in coding order and read them back."""
    okf, _ = _milestone(milestone, repo_dir, amend=amend)
    result = crud.set_milestone_epics(okf.graph, milestone, order)
    if not result.ok:
        raise WorkflowFailed(result.message)
    logger.info(result.message)
    return _read(milestone, repo_dir, amend=amend)


__all__ = ["done_epics", "milestone_epics", "name_epics"]
