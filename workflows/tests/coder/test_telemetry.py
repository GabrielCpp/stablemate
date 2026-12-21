"""The rework budgets, as span dimensions."""
from __future__ import annotations

from collections.abc import Callable

import pytest
from workhorse.pyflow import Workflow
from workhorse.pyflow.engine import Engine, RunEnv
from workhorse_workflows.coder.dev.dev import Dev
from workhorse_workflows.coder.qa.qa import Qa
from workhorse_workflows.coder.review.review import Review
from workhorse_workflows.coder.spec.spec import Spec
from workhorse_workflows.coder.story_line import Coder
from workhorse_workflows.coder.work_item import Item, Work
from workhorse_workflows.coder.work_item import work as listing
from workhorse_workflows.kit.telemetry import (
    progress_verdict,
    verdict_labels,
)


def test_verdicts_skip_the_gate_that_has_not_run():
    """Blank means "has not spoken", which is distinct from "found nothing wrong"."""
    source = {"audit_verdict": "refuted", "assessment_disposition": ""}
    labels = verdict_labels(source, "qa", ("audit_verdict", "assessment_disposition"))
    assert labels == {"qa.audit_verdict": "refuted"}


def test_progress_verdict_names_what_a_pass_bought():
    """The six outcomes, as a table."""
    cases = [
        (None, ["D1"], "first_pass"),
        (["D1", "D2"], [], "cleared"),
        (None, [], "cleared"),
        (["D1", "D2"], ["D1"], "reduced"),
        (["D1"], ["D1", "D2"], "regressed"),
        (["D1", "D2"], ["D1", "D2"], "stalled"),
        (["D1", "D2"], ["D3", "D4"], "churned"),
    ]
    for previous, current, expected in cases:
        assert progress_verdict(previous, current) == expected, (previous, current)


def test_a_pass_that_closed_two_and_opened_two_is_not_a_stall():
    """`churned` is deliberately distinct from `stalled`, and this is the whole reason the helper compares identities rather than counts."""
    assert progress_verdict(["D1", "D2"], ["D3", "D4"]) == "churned"
    assert progress_verdict(["D1", "D2"], ["D1", "D2"]) == "stalled"


def test_an_empty_baseline_is_a_first_pass_not_a_reduction():
    """A lane that has never failed carries no ids, and must not read as "had zero findings, now has two, therefore regressed"."""
    assert progress_verdict(None, ["G:a.py::b"]) == "first_pass"
    assert progress_verdict([], ["G:a.py::b"]) == "first_pass"


WORK = Work(item=Item(id="04-tabs", kind="story", payload={"story_id": "ACME-4", "epic": "ACME-1"}))


@pytest.mark.parametrize("flow", [Spec(work=WORK), Dev(work=WORK), Review(work=WORK), Qa(work=WORK)], ids=lambda flow: type(flow).__name__)
def test_a_story_flow_labels_its_run_with_the_item_the_story_and_the_epic(flow: Workflow):
    assert flow.labels() == {"work_id": "04-tabs", "story": "ACME-4", "epic": "ACME-1"}


def test_the_coder_labels_its_run_with_the_story_it_took(env: Callable[..., RunEnv]):
    flow = Coder()
    flow._bind(Engine(env()))  # pyright: ignore[reportPrivateUsage]
    held = listing.worklist(flow.run_dir)
    _ = listing.file(held, listing.story_items([{"slug": "04-tabs", "id": "ACME-4", "epic": "ACME-1"}]), by="launch")
    _ = held.claim(1, kind=listing.STORY, strict=True)

    labels = flow.labels()
    assert (labels["work_id"], labels["story"], labels["epic"]) == ("04-tabs", "ACME-4", "ACME-1")
