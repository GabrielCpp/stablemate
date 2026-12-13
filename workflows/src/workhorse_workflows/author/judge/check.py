"""The faults of a split that need no agent to find."""
from __future__ import annotations

import logging
from pathlib import Path

from ostler import registry
from ostler.model import read_doc
from workhorse_workflows.author import blueprint
from workhorse_workflows.author.epic_split.value import Epics
from workhorse_workflows.author.judge.value import Defect, StoriesSplit
from workhorse_workflows.author.request.value import Request

COVERAGE = "I1"
SHAPE = "Story Shape"
THIN = "Epic Split"


@blueprint.node
def count_journeys(logger: logging.Logger, milestone: str) -> int:
    """Count the user journeys of a milestone folder."""
    journeys = read_doc(Path(milestone) / "milestone.md").find_section(registry.MILESTONE_JOURNEYS_HEADING)
    return 0 if journeys is None else len(journeys.children)


def _line_defects(target: str, named: list[str], known: set[str]) -> list[Defect]:
    if not named:
        return [Defect(kind="wrong", breaks=COVERAGE, target=target, repair="name at least one request line in `lines`")]
    return [
        Defect(kind="wrong", breaks=line, target=target, repair=f"{line} is no line of the request, so remove it")
        for line in named
        if line not in known
    ]


def _uncovered(scope: list[str], held: list[list[str]], noun: str) -> list[Defect]:
    covered = {line for lines in held for line in lines}
    return [
        Defect(kind="missing", breaks=line, target="the split", repair=f"cover {line} in {noun}")
        for line in scope
        if line not in covered
    ]


def epic_defects(request: Request, split: Epics, journeys: int) -> list[Defect]:
    """The check faults of the milestone's epics."""
    known = {line.id for line in request.lines}
    found: list[Defect] = []
    for epic in split.epics:
        found += _line_defects(f"epic {epic.id}", epic.lines, known)
    found += _uncovered([line.id for line in request.lines], [e.lines for e in split.epics], "an epic")
    count = len(split.epics)
    if count >= 2 and journeys < 2 * count:
        found.append(
            Defect(
                kind="wrong",
                breaks=THIN,
                target="the split",
                repair=(
                    f"{count} epics from {journeys} user journey(s) is too thin: each epic holds at least two, "
                    f"so merge them into {max(1, journeys // 2)}"
                ),
            )
        )
    return found


def story_defects(split: StoriesSplit, shape: dict[str, list[str]]) -> list[Defect]:
    """The check faults of one epic's stories, given the shape faults of each story by id."""
    scope = set(split.epic.lines)
    found: list[Defect] = []
    for story in split.stories:
        target = f"story {story.id}"
        found += _line_defects(target, [line for line in story.lines if line in scope], scope)
        found += [
            Defect(kind="extra", breaks=line, target=target, repair=f"{line} is no line of epic {split.epic.id}, so remove it")
            for line in story.lines
            if line not in scope
        ]
        found += [Defect(kind="wrong", breaks=SHAPE, target=target, repair=fault) for fault in shape.get(story.id, [])]
    found += _uncovered(split.epic.lines, [s.lines for s in split.stories], "a story")
    return found


__all__ = ["count_journeys", "epic_defects", "story_defects"]
