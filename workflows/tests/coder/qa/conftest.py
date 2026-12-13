"""The fixtures the QA flow's tests share."""
from __future__ import annotations

import pytest

from coder.qa.parked import _Resolve
from workhorse_workflows.coder.qa import qa as qa_flow


@pytest.fixture
def resolve(monkeypatch: pytest.MonkeyPatch) -> _Resolve:
    stand_in = _Resolve()
    monkeypatch.setattr(qa_flow, "Resolve", stand_in.flow)
    return stand_in
