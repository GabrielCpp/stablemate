"""Whether the app does what a use case says, read from the scenario that plays it and never typed on the page."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ostler import deliveries
from ostler._vendor.stablemate_core import books
from ostler.model import load
from ostler.servicebook.loading import BookError
from ostler.servicebook.scenarios import UseCase, over, read_manual
from ostler.textsources import DESIGN, USE_CASE

if TYPE_CHECKING:
    from ostler.model import Graph
    from ostler.textindex import TextIndex
    from ostler.textrows import Play

PLANNED = "status: planned"
UNPLAYED = "status: no test plays this use case, so nothing shows whether the app does it"


def with_status(ti: TextIndex, graph: Graph, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    root = books.book_home(graph.code or graph.root)
    pages = deliveries.Pages(root)
    told = list(deliveries.deliveries(load(graph.code or graph.root), pages))
    cases = {hit["path"]: _cases(root, hit["path"]) for hit in hits if hit["type"] == USE_CASE}
    answered: list[dict[str, Any]] = []
    for hit in hits:
        by = _by_story(pages, told, hit) if hit["type"] in (USE_CASE, DESIGN) else ""
        if hit["type"] == USE_CASE and not by.startswith(PLANNED):
            plays = ti.plays(f"{hit['path']}#{hit['anchor']}")
            by = status(root, cases[hit["path"]].get(hit["anchor"]), plays) if plays or not by else by
        answered.append({**hit, "status": by} if by else hit)
    return answered


def _by_story(pages: deliveries.Pages, told: list[deliveries.Delivery], hit: dict[str, Any]) -> str:
    """What the stories say of the place a hit names: the open ones that will make it true, else the done ones that did."""
    here = deliveries.Place(hit["path"], hit["anchor"])
    same = [each for each in told if each.place.page == here.page and (pages.holds(each.place, here) or pages.holds(here, each.place))]
    planned = [each for each in same if each.open]
    if planned:
        waits = "; ".join(dict.fromkeys(f"{_part(here, each.place)}by {each.by}" for each in planned))
        rest = "the book says what the app does today" if hit["type"] == DESIGN else "that part is not built yet"
        return f"{PLANNED}, {waits}; {rest}"
    if same and (hit["type"] == DESIGN or _whole(pages, here, same)):
        return "status: today, delivered " + " and ".join(dict.fromkeys(f"by {each.by}" for each in same))
    return ""


def _part(here: deliveries.Place, place: deliveries.Place) -> str:
    if place.steps:
        return f"{str(place).partition(' ')[2]} "
    return "" if place.anchor == here.anchor else f"#{place.anchor} "


def _whole(pages: deliveries.Pages, here: deliveries.Place, same: list[deliveries.Delivery]) -> bool:
    return set(pages.cases(here.page).get(here.anchor, ())) <= {step for each in same for step in each.place.steps}


def _cases(root: Path, page: str) -> dict[str, UseCase]:
    try:
        return {case.code: case for case in read_manual(root / page, page)}
    except (BookError, OSError):
        return {}


def status(root: Path, case: UseCase | None, plays: list[Play]) -> str:
    if not plays:
        return UNPLAYED
    return "status: " + "; ".join(f"{_said(root, case, json.loads(play.steps))} ({play.scenario})" for play in plays)


def _said(root: Path, case: UseCase | None, steps: list[dict[str, str]]) -> str:
    waits = bool(steps) and ("missing" in steps[-1] or "due" in steps[-1])
    told = case.steps[:len(steps)] if case and waits else case.steps if case else None
    if tuple(step["text"] for step in steps) != told:
        return "unknown, because its test quotes other steps than the manual"
    for number, step in enumerate(steps, start=1):
        before = "" if number == 1 else f"; a test plays the steps before {number}"
        if "missing" in step:
            return f"the app does not do step {number} yet, it lacks {step['missing']}{before}"
        if "due" in step:
            if over(root, step["due"]):
                return f"unknown from step {number}, because its test waits on {step['due']}, which has no work left{before}"
            return f"promised, not built: step {number} and on wait for {step['due']}{before}"
    return "a test plays every step"
