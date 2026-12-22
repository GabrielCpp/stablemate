"""A launch that contradicts itself is refused before the settle handoff touches a repository."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import pytest
from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.coder.story_line import Coder
from workhorse_workflows.coder.launch.rule import check_launch

CONTRADICTIONS = [
    ({"mode": "all"}, "mode='all' is none of: milestone, epic, story"),
    ({"mode": "epic", "epic": "EPIC-1", "story": "STORY-1"}, "works one epic: drop story="),
    ({"story": "STORY-1"}, "works one milestone: drop story="),
    ({"epic": "EPIC-1"}, "works one milestone: drop epic="),
    ({"mode": "epic", "epic": "EPIC-1", "milestone": "0001-launch"}, "works one epic: drop milestone="),
    ({"mode": "story"}, "requires the name of one story"),
    ({"mode": "epic"}, "requires the name of one epic"),
]


@pytest.mark.parametrize(("launch", "refusal"), CONTRADICTIONS)
def test_the_launch_check_refuses_a_contradiction(launch: dict[str, str], refusal: str) -> None:
    with pytest.raises(WorkflowFailed, match=refusal):
        check_launch(logging.getLogger("test.launch"), **launch)


def test_a_contradicting_launch_never_reaches_the_settle_handoff(
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handoffs: list[str] = []
    monkeypatch.setattr(Coder, "handoff", lambda self, flow, **_kw: handoffs.append(flow.__name__))

    with pytest.raises(WorkflowFailed, match="works one milestone: drop epic="):
        drive_flow(Coder(story="STORY-1", epic="EPIC-1"), env(), object())

    assert handoffs == []
