"""What the story line keeps of a check: remarks as debt and the proof."""
from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from _epics import spec_dir
from ostler import Ostler
from workhorse.pyflow.engine import RunEnv
from workhorse.worklist import WorkItem

from coder.story_line.stubs import _Agent, _Sub
from workhorse_workflows.coder.qa.check import CHECK_FILE
from workhorse_workflows.coder.qa.value import CheckRecord, QaDefect, QaRemark
from workhorse_workflows.coder.story_line import Coder
from workhorse_workflows.coder.story_line.proof import run_proof
from workhorse_workflows.coder.work_item import CASE, Outcome


def _remark(target: str = "src/links.py:9") -> WorkItem:
    return WorkItem(
        id="STORY-1/case-ab12",
        kind=CASE,
        status="pending",
        payload={"item": "STORY-1", "summary": f"{target}: a copy that agrees", "cause": "call the helper", "target": target, "category": "Reuse"},
    )


def _store(check: CheckRecord) -> Path:
    folder = spec_dir("STORY-1")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / CHECK_FILE).write_text(check.model_dump_json(), encoding="utf-8")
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
    sub.reviews = [Outcome(status="passed", remarks=[_remark(target)], checked=True)]

    drive_flow(Coder(), env(), _Agent())

    assert sub.calls.count("Dev") == 1, sub.calls
    [record] = Ostler(repo).records().records
    assert (record.repo, record.area, record.pattern, record.source_story) == ("acme", area, "reuse", "ID-STORY-1"), record
    assert record.summary == f"{target}: a copy that agrees", record


def test_the_proof_opens_on_who_checked_the_change_and_names_what_nothing_proved(
    epic: Callable[..., Path], logger: logging.Logger
) -> None:
    repo = epic()
    folder = _store(
        CheckRecord(
            closed=True,
            defects=[QaDefect(target="src/a.py:1", issue="wrong", breaks="criterion", number=1, repo="acme", test="t.py::t", command="t", failure="t")],
            remarks=[QaRemark(target="src/a.py:2", issue="a copy", category="Reuse", cause="call it")] * 2,
        )
    )
    (folder / "qa-review.md").write_text(
        "# QA\n\n| criterion | verdict | evidence |\n| --- | --- | --- |\n"
        "| 1. the thing exists | played | run 1 |\n"
        "| 2. the thing \\| is fast | unobserved | |\n\n## Notes\n\n| 3. not a criterion | none | |\n",
        encoding="utf-8",
    )

    said = run_proof(logger, ["STORY-1"], repo_dir=str(repo))

    first = said.splitlines()[0]
    assert first.startswith("A fresh agent session that did not write the change checked each of 1 story(ies)."), said
    assert "left 1 failing test(s) that the builder then made pass, and filed 2 remark(s) as debt" in first, said
    assert "- **STORY-1**: 2 acceptance criteria. 1 played." in said, said
    assert "  - Not proven: 2. the thing \\| is fast" in said, said
    assert "not a criterion" not in said, said


def test_a_story_nobody_checked_is_said_to_be_so(epic: Callable[..., Path], logger: logging.Logger) -> None:
    repo = epic()

    said = run_proof(logger, ["STORY-1"], repo_dir=str(repo))

    assert said.startswith("No recorded check covers 1 of its 1 story(ies)."), said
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
