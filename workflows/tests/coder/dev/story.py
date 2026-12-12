"""The story, the epic and the dev flow every dev flow test builds on."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from workhorse.worklist import WorkItem

from workhorse_workflows.coder.dev.dev import Dev
from workhorse_workflows.coder.work_item import STORY as STORY_KIND
from workhorse_workflows.coder.work_item import Work

EPIC = "EPIC-1"
STORY = "STORY-1"

STORY_MD = """---
id: STORY-1
type: story
services: [api, web]
---

# Story STORY-1

## Dependencies

(none)

## Fixtures

(none)

## Context

Users need links that only point inside the site.

## Acceptance Criteria

- a relative link destination is rejected

## Non-Functional Acceptance Criteria

(none)

## Technical Notes

- the check lives in the api's link validator

## Implementation Status

- **Status**: Not started
"""


def make_work(problems: tuple[str, ...] = ()) -> Work:
    item = WorkItem(id=STORY, kind=STORY_KIND, status="active", payload={"epic": EPIC, "story_id": STORY})
    return Work(item=item, problems=list(problems))


def make_dev(
    docs: Path,
    operator_mode: Literal["auto", "human", "operator"] = "auto",
    problems: tuple[str, ...] = (),
) -> Dev:
    return Dev(work=make_work(problems), operator_mode=operator_mode)
