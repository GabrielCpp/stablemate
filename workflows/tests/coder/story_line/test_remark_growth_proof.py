"""What the story line keeps of a review: remarks as debt, the growth of the change and the proof."""
from __future__ import annotations

import logging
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
from workhorse_workflows.coder.story_line.growth import story_growth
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


def test_the_growth_sets_the_lines_now_beside_the_lines_at_the_first_reading(
    epic: Callable[..., Path], git: Git, logger: logging.Logger
) -> None:
    repo = epic()
    git(repo, "checkout", "-q", "-b", "story")
    (repo / "a.py").write_text("x = 1\n" * 3, encoding="utf-8")
    git(repo, "add", "a.py")
    git(repo, "commit", "-qm", "feat: a\n\nStory: STORY-1")
    first = git(repo, "rev-parse", "HEAD").stdout.strip()
    (repo / "b.py").write_text("y = 1\n" * 8, encoding="utf-8")
    git(repo, "add", "b.py")
    git(repo, "commit", "-qm", "fix: b\n\nStory: STORY-1")
    folder = _store(StoryReview(first_heads={str(repo): first}, readings=2))

    said = story_growth(logger, str(folder), ["STORY-1"])

    assert "changed 3 lines" in said and "changes 11 lines now, after 2 reading(s)" in said, said


def test_a_story_no_review_read_has_no_growth(epic: Callable[..., Path], logger: logging.Logger) -> None:
    epic()

    assert story_growth(logger, str(spec_dir("STORY-1")), ["STORY-1"]) == ""
