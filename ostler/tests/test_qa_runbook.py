"""The plan a person reads names every step the plan's code runs, in numbered steps with a verdict rule, or validation refuses it."""

from __future__ import annotations

from pathlib import Path

from ostler.qa.run import cmd_validate
from ostler.qa.runbook import runbook_problems, step_labels

PLAN = '''\
from ostler_qa import Qa, plan, scenario, target

plan(run_id="qa-run-1", story="story-1")

api = target("api")


def _sign_in(qa: Qa) -> None:
    with qa.step("sign in as the clerk"):
        qa.check("signed in", True, actual=str("ok"), expected="ok", covers=["ac:1"])


@scenario(target=api, mechanism="live", covers=["ac:1"])
def the_clerk_saves_a_contact(qa: Qa) -> None:
    """A clerk saves a contact."""
    _sign_in(qa)
    with qa.step("save the contact"):
        qa.check("the contact is stored", True, actual=str("ok"), expected="ok", covers=["ac:1"])
'''

RUNBOOK = """\
---
story: story-1
---
# QA plan: contacts

## A clerk saves a contact (`the-clerk-saves-a-contact`)

Proves criterion 1.

### 1) sign in as the clerk

The tester signs in with the clerk account.

Verdict: pass when the home screen greets the clerk.

### 2) save the contact

The tester fills the form and saves it.

```bash
# a comment inside a command is no heading
```

**Verdict:** pass when the list shows the new contact.

## Setup

The api target answers its health check.
"""


def _spec(tmp_path: Path, runbook: str | None = RUNBOOK) -> Path:
    spec = tmp_path / "docs/specs/story-1"
    spec.mkdir(parents=True, exist_ok=True)
    (spec / "qa_plan.py").write_text(PLAN, encoding="utf-8")
    if runbook is not None:
        (spec / "qa-plan.md").write_text(runbook, encoding="utf-8")
    return spec


def test_the_steps_of_a_scenario_are_read_from_its_code_through_its_helpers() -> None:
    assert step_labels(PLAN) == {"the-clerk-saves-a-contact": ["sign in as the clerk", "save the contact"]}


def test_a_runbook_whose_steps_are_the_plans_steps_is_accepted(tmp_path: Path) -> None:
    assert runbook_problems(_spec(tmp_path), PLAN) == []


def test_a_plan_with_no_runbook_is_not_judged_on_one(tmp_path: Path) -> None:
    assert runbook_problems(_spec(tmp_path, None), PLAN) == []


def test_a_step_the_plan_runs_and_the_runbook_omits_is_named(tmp_path: Path) -> None:
    spec = _spec(tmp_path, RUNBOOK.replace("### 2) save the contact", "### 2) store it"))

    problems = runbook_problems(spec, PLAN)

    assert any("the plan runs the step 'save the contact'" in problem for problem in problems)
    assert any("step 2) store it: the plan opens no `qa.step` with that label" in problem for problem in problems)


def test_a_step_with_no_verdict_rule_is_named(tmp_path: Path) -> None:
    spec = _spec(tmp_path, RUNBOOK.replace("Verdict: pass when the home screen greets the clerk.", ""))

    [problem] = runbook_problems(spec, PLAN)

    assert "step 1) sign in as the clerk: no `Verdict:` line" in problem


def test_a_scenario_the_runbook_never_names_is_refused(tmp_path: Path) -> None:
    spec = _spec(tmp_path, RUNBOOK.replace("(`the-clerk-saves-a-contact`)", ""))

    [problem] = runbook_problems(spec, PLAN)

    assert "no section for scenario `the-clerk-saves-a-contact`" in problem


def test_a_table_and_misnumbered_steps_are_refused(tmp_path: Path) -> None:
    spec = _spec(tmp_path, RUNBOOK.replace("### 2) save", "### 3) save") + "\n| target | url |\n|---|---|\n")

    problems = runbook_problems(spec, PLAN)

    assert any("holds a table" in problem for problem in problems)
    assert any("numbered [1, 3]" in problem for problem in problems)


def test_validation_refuses_a_plan_whose_runbook_drifted_from_its_steps(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    assert cmd_validate(spec / "qa_plan.py", root=tmp_path).status == "passed"

    (spec / "qa-plan.md").write_text(RUNBOOK.replace("### 2) save the contact", "### 2) store it"), encoding="utf-8")
    outcome = cmd_validate(spec / "qa_plan.py", root=tmp_path)

    assert outcome.status == "invalid"
    assert any("save the contact" in problem for problem in outcome.data["problems"])
