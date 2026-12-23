"""Whether the app does what a use case says, read from the scenario that plays it and never typed on the page."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ostler._vendor.stablemate_core import books
from ostler.servicebook.loading import BookError
from ostler.servicebook.scenarios import UseCase, over, read_manual

if TYPE_CHECKING:
    from ostler.model import Graph
    from ostler.textindex import TextIndex
    from ostler.textrows import Play

UNPLAYED = "status: no test plays this use case, so nothing shows whether the app does it"


def with_status(ti: TextIndex, graph: Graph, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    root = books.book_home(graph.code or graph.root)
    pages = {hit["path"]: _cases(root, hit["path"]) for hit in hits if hit["type"] == "use-case"}
    return [
        {**hit, "status": status(root, pages[hit["path"]].get(hit["anchor"]), ti.plays(f"{hit['path']}#{hit['anchor']}"))}
        if hit["type"] == "use-case" else hit
        for hit in hits
    ]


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
