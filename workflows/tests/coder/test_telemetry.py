"""The rework budgets, as span dimensions."""
from __future__ import annotations


from workhorse_workflows.coder.scenario_qa.scenario_qa import ScenarioQa
from workhorse_workflows.coder.work_item import Item, Work
from workhorse_workflows.author.epic_edit.flow import EpicEdit
from workhorse_workflows.kit.telemetry import (
    counter_labels,
    progress_verdict,
    verdict_labels,
)


def test_counters_are_prefixed_and_stringified():
    labels = counter_labels({"rework": 2, "review_rework": 0}, "docs", ("rework", "review_rework"))
    assert labels == {"docs.rework": "2", "docs.review_rework": "0"}


def test_a_counter_the_state_does_not_carry_is_absent_not_zero():
    """`implement` has no repair-lap parameter, so it has no opinion about that budget."""
    labels = counter_labels({"plan_rework": 1}, "dev", ("plan_rework", "fix_lap"))
    assert labels == {"dev.plan_rework": "1"}


def test_a_bool_is_not_an_attempt_count():
    """`bool` is an `int` subclass in Python, and a state can carry flags beside counters."""
    assert counter_labels({"bonus_used": True}, "qa", ("bonus_used",)) == {}


def test_verdicts_skip_the_gate_that_has_not_run():
    """Blank means "has not spoken", which is distinct from "found nothing wrong"."""
    source = {"audit_verdict": "refuted", "assessment_disposition": ""}
    labels = verdict_labels(source, "qa", ("audit_verdict", "assessment_disposition"))
    assert labels == {"qa.audit_verdict": "refuted"}


def test_epic_edit_reports_reworks_and_omits_defaulted_absent_counters():
    flow = EpicEdit(epic="accounts")
    assert flow.state_labels({"reworks": 2}) == {
        "work_id": "accounts",
        "epic": "accounts",
        "epic_edit.reworks": "2",
    }
    assert "epic_edit.reworks" not in flow.state_labels({})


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


def test_scenario_qa_labels_its_run_with_the_work_item():
    flow = ScenarioQa(work=Work(item=Item(id="04-tabs", kind="story")))
    assert flow.labels() == {"work_id": "04-tabs"}
