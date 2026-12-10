"""A launch that contradicts itself is refused before the settle handoff touches a repository."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import pytest
from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.coder.story_line import Coder
from workhorse_workflows.coder.shared.launch import check_launch

CONTRADICTIONS = [
    ({"story": "STORY-1", "epic": "EPIC-1", "mode": ""}, "names both story="),
    ({"story": "STORY-1", "epic": "EPIC-1", "mode": "epic"}, "names both"),
    ({"story": "STORY-1", "epic": "", "mode": "all"}, "mode='all' works every epic: drop story="),
    ({"story": "", "epic": "EPIC-1", "mode": "all"}, "mode='all' works every epic: drop epic="),
    ({"story": "", "epic": "", "mode": "story"}, "requires a story"),
    ({"story": "", "epic": "", "mode": "epic"}, "requires an epic"),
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

    with pytest.raises(WorkflowFailed, match="names both story="):
        drive_flow(Coder(story="STORY-1", epic="EPIC-1"), env(), object())

    assert handoffs == []
