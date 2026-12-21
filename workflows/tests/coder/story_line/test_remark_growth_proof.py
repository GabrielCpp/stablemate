"""What the story line keeps of a review: remarks as debt, the growth of the change and the proof."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from _epics import spec_dir
from ostler import Ostler
from workhorse.pyflow.engine import RunEnv
from workhorse.worklist import WorkItem

from coder.story_line.stubs import _Agent, _Sub
from workhorse_workflows.coder.review.nodes import REPORT_JSON
from workhorse_workflows.coder.review.value import ReviewOutcome, StoryReview
from workhorse_workflows.coder.story_line import Coder
from workhorse_workflows.coder.work_item import DEFECT

Git = Callable[..., subprocess.CompletedProcess]


def _remark(target: str) -> WorkItem:
    return WorkItem(
        id="STORY-1/defect-ab12",
        kind=DEFECT,
        status="pending",
        payload={"item": "STORY-1", "summary": f"{target}: a copy that agrees", "cause": "call the helper", "target": target, "category": "Reuse"},
    )


def _store(review: StoryReview) -> Path:
    folder = spec_dir("STORY-1")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / REPORT_JSON).write_text(review.model_dump_json(), encoding="utf-8")
    return folder


@pytest.mark.parametrize(
    ("target", "area"), [("acme/src/links.py:12", "src"), ("src/links.py:12", "src"), ("links.py:12", "untriaged")]
)
def test_a_remark_is_filed_as_debt_and_sends_nobody_back(
    target: str,
    area: str,
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub = _Sub(repo).install(monkeypatch)
    sub.reports = [ReviewOutcome(status="clean", remarks=[_remark(target)])]

    drive_flow(Coder(), env(), _Agent())

    assert sub.calls.count("Dev") == 1, sub.calls
    [record] = Ostler(repo).records().records
    assert (record.repo, record.area, record.pattern, record.source_story) == ("acme", area, "reuse", "STORY-1"), record
    assert record.summary == f"{target}: a copy that agrees", record
