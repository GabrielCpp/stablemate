"""The fixtures the QA flow's tests share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from coder.qa.parked import _Resolve
from workhorse_workflows.coder.qa import asking, nodes
from workhorse_workflows.coder.qa import qa as qa_flow
from workhorse_workflows.coder.review import review as review_flow


@pytest.fixture
def resolve(monkeypatch: pytest.MonkeyPatch) -> _Resolve:
    stand_in = _Resolve()
    monkeypatch.setattr(review_flow, "Resolve", stand_in.flow)
    monkeypatch.setattr(qa_flow, "Resolve", stand_in.flow)
    return stand_in


@pytest.fixture(autouse=True)
def scripted_books(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Send each question of a reading through `run_tool`, where the tests script the answers."""
    if request.node.get_closest_marker("one_process"):
        return

    @contextmanager
    def separate() -> Iterator[Any]:
        yield nodes.play_tool

    monkeypatch.setattr(asking, "one_process", separate)
