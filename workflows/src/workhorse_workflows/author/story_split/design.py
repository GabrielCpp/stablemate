"""The system design pages a milestone links."""
from __future__ import annotations

import logging

from ostler.milestones import MilestoneSelectionError
from ostler.system_design import linked
from pydantic import BaseModel, Field
from workhorse.pyflow import dry_run
from workhorse_workflows.author import blueprint
from workhorse_workflows.author.request.request import pick_milestone, undelivered_places
from workhorse_workflows.kit.paths import agents_repo_root, ostler_for


class DesignPage(BaseModel):
    """One linked page and the files it places."""

    page: str = Field(description="The page's path.")
    title: str = Field(description="The page's title.")
    paths: list[str] = Field(description="The files the page places.")


@dry_run(pages=[])
class Design(BaseModel):
    """The linked pages of the milestone."""

    pages: list[DesignPage] = Field(description="Each linked page.")


@dry_run(places=[])
class Undelivered(BaseModel):
    """The places of the linked pages that no story delivers."""

    places: list[str] = Field(description="Each place, as a story's `delivers` list names it.")


def design_rows(milestone: str, repo_dir: str, amend: bool = False) -> list[DesignPage]:
    """The pages the milestone links, none when it cannot be selected."""
    try:
        found = pick_milestone(ostler_for(repo_dir), milestone, amend=amend)
    except MilestoneSelectionError:
        return []
    rows = linked.linked_pages(found.path, agents_repo_root(repo_dir))
    return [DesignPage(page=r["page"], title=r["title"], paths=r["paths"]) for r in rows]


@blueprint.node
def design_pages(logger: logging.Logger, milestone: str, repo_dir: str = "", amend: bool = False) -> Design:
    """List the system design pages the milestone links."""
    pages = design_rows(milestone, repo_dir, amend=amend)
    logger.info("%d linked design page(s)", len(pages))
    return Design(pages=pages)


@blueprint.node
def undelivered(logger: logging.Logger, milestone: str, repo_dir: str = "", amend: bool = False) -> Undelivered:
    """List each place of the linked pages and target folder that no story delivers."""
    planning = ostler_for(repo_dir).reload()
    found = pick_milestone(planning, milestone, amend=amend)
    places = undelivered_places(planning.graph, found)
    logger.info("%d place(s) no story delivers", len(places))
    return Undelivered(places=places)


__all__ = ["Design", "DesignPage", "Undelivered", "design_pages", "design_rows", "undelivered"]
