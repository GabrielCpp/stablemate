"""The launch parameters the Coder workflow validates before any run starts."""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow.run import _instantiate

from workhorse_workflows.coder.story_line import Coder
from workhorse_workflows.coder.story_line import story_line as coder_main
from workhorse_workflows.coder.launch.story import refuse_contradiction


def test_coder_has_no_commit_delivery() -> None:
    with pytest.raises(ValidationError):
        Coder.model_validate({"delivery": "commit"})
    with pytest.raises(ValidationError):
        Coder.model_validate({"branch": "ACME-3"})


def test_every_handoff_to_a_flow_with_agent_turns_passes_turn_minutes() -> None:
    tree = ast.parse(Path(coder_main.__file__).read_text(encoding="utf-8"))
    handoffs = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "handoff"
    ]

    assert handoffs
    inherited = "turn_minutes" in Coder.injects
    taking: set[str] = set()
    for call in handoffs:
        child = getattr(coder_main, ast.unparse(call.args[0]))
        passed = "turn_minutes" in {k.arg for k in call.keywords}
        if "turn_minutes" in child.model_fields:
            taking.add(child.__name__)
            assert passed or inherited, ast.unparse(call)
    assert {"Dev", "Review"} <= taking, taking


@pytest.mark.parametrize("value", [0, -1, 1.5, "abc"])
def test_turn_minutes_must_be_a_positive_whole_number(value: Any) -> None:
    with pytest.raises(WorkflowFailed, match="turn_minutes"):
        _instantiate(Coder, {"turn_minutes": value})


def test_a_launch_that_still_sets_review_minutes_is_refused() -> None:
    with pytest.raises(WorkflowFailed, match="review_minutes"):
        _instantiate(Coder, {"review_minutes": 20})


def _groom_launch(given: dict[str, Any]) -> Coder:
    from workhorse.catalog import entry_for, validate_params

    from workhorse_workflows.coder.launch.command import workflow

    entry = entry_for(workflow, "workhorse-coder")
    params = validate_params(entry.params, given, apply_defaults=True)
    return Coder(**{k: v for k, v in params.items() if k in Coder.model_fields})


@pytest.mark.parametrize(
    ("given", "refusal"),
    [
        ({"story": "ACME-1"}, "mode='milestone' works one milestone: drop story='ACME-1' or set mode='story'"),
        ({"epic": "acme-epic"}, "mode='milestone' works one milestone: drop epic='acme-epic' or set mode='epic'"),
    ],
)
def test_a_milestone_run_refuses_a_named_story_or_epic(given: dict[str, Any], refusal: str) -> None:
    run = _groom_launch(given)
    with pytest.raises(WorkflowFailed, match=re.escape(refusal)):
        refuse_contradiction(run.mode, run.milestone, run.epic, run.story)


@pytest.mark.parametrize("given", [{}, {"mode": "milestone"}, {"milestone": "0001-launch"}, {"story": "ACME-1", "mode": "story"}, {"epic": "acme-epic", "mode": "epic"}])
def test_a_launch_with_every_default_filled_is_accepted(given: dict[str, Any]) -> None:
    run = _groom_launch(given)
    refuse_contradiction(run.mode, run.milestone, run.epic, run.story)
