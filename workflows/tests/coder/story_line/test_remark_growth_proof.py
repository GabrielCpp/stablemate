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
from workhorse_workflows.coder.story_line.proof import run_proof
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
    assert (record.repo, record.area, record.pattern, record.source_story) == ("acme", area, "reuse", "ID-STORY-1"), record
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


def test_the_proof_opens_on_who_read_the_change_and_names_what_nothing_proved(
    epic: Callable[..., Path], logger: logging.Logger
) -> None:
    repo = epic()
    folder = _store(StoryReview(readings=3, confirmed=4, closed=4, remarks=2))
    (folder / "qa-review.md").write_text(
        "# QA\n\n| criterion | verdict | evidence |\n| --- | --- | --- |\n"
        "| 1. the thing exists | played | run 1 |\n"
        "| 2. the thing \\| is fast | unobserved | |\n\n## Notes\n\n| 3. not a criterion | none | |\n",
        encoding="utf-8",
    )

    said = run_proof(logger, ["STORY-1"], repo_dir=str(repo))

    first = said.splitlines()[0]
    assert first.startswith("Fresh agent sessions that did not write this change read it 3 time(s)."), said
    assert "confirmed 4 defect(s), saw 4 closed and filed 2 remark(s)" in first, said
    assert "- **STORY-1**: 2 acceptance criteria. 1 played." in said, said
    assert "  - Not proven: 2. the thing \\| is fast" in said, said
    assert "not a criterion" not in said, said


def test_the_proof_names_each_defect_no_reading_saw_closed(epic: Callable[..., Path], logger: logging.Logger) -> None:
    repo = epic()
    closed, kept, brought = (
        WorkItem(id=f"STORY-1/defect-{n}", kind=DEFECT, status="pending", payload={"summary": f"case {n}"}) for n in (1, 2, 3)
    )
    _store(
        StoryReview(
            earlier=[ReviewOutcome(status="findings", defects=[closed, kept])],
            report=ReviewOutcome(status="findings", defects=[brought], closed=[closed.id], still_open=[kept.id]),
            readings=2,
        )
    )

    said = run_proof(logger, ["STORY-1"], repo_dir=str(repo))

    left = [line for line in said.splitlines() if "Left open by review" in line]
    assert left == ["  - Left open by review: case 2", "  - Left open by review: case 3"], said


def test_a_story_nothing_read_or_checked_is_said_to_be_so(epic: Callable[..., Path], logger: logging.Logger) -> None:
    repo = epic()

    said = run_proof(logger, ["STORY-1"], repo_dir=str(repo))

    assert said.startswith("No recorded review read 1 of its 1 story(ies)."), said
    assert "- **STORY-1**: QA left no verdict." in said, said


def test_ship_is_handed_the_proof_of_the_stories_the_run_closed(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sub = _Sub(epic(count=2)).install(monkeypatch)

    drive_flow(Coder(), env(), _Agent())

    (lane,) = sub.ship_seen
    assert "**STORY-1**" in lane.proof and "**STORY-2**" in lane.proof, lane.proof
