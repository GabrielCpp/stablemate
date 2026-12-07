"""The launch parameters the Coder workflow validates before any run starts."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow.run import _instantiate

from workhorse_workflows.coder.main import Coder
from workhorse_workflows.coder.main import flow as coder_main


def test_coder_has_no_commit_delivery() -> None:
    with pytest.raises(ValidationError):
        Coder.model_validate({"delivery": "commit"})
    with pytest.raises(ValidationError):
        Coder.model_validate({"branch": "ACME-3"})


def test_every_handoff_passes_turn_minutes() -> None:
    tree = ast.parse(Path(coder_main.__file__).read_text(encoding="utf-8"))
    handoffs = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "handoff"
    ]

    assert len(handoffs) == 8, len(handoffs)
    for call in handoffs:
        assert "turn_minutes" in {k.arg for k in call.keywords}, ast.unparse(call)


@pytest.mark.parametrize("value", [0, -1, 1.5, "abc"])
def test_turn_minutes_must_be_a_positive_whole_number(value: Any) -> None:
    with pytest.raises(WorkflowFailed, match="turn_minutes"):
        _instantiate(Coder, {"turn_minutes": value})


def test_a_launch_that_still_sets_review_minutes_is_refused() -> None:
    with pytest.raises(WorkflowFailed, match="review_minutes"):
        _instantiate(Coder, {"review_minutes": 20})


def _groom_launch(given: dict[str, Any]) -> Coder:
    from workhorse.catalog import entry_for, validate_params

    from workhorse_workflows.coder.workflow import workflow

    entry = entry_for(workflow, "workhorse-coder")
    params = validate_params(entry.params, given, apply_defaults=True)
    return Coder(**{k: v for k, v in params.items() if k in Coder.model_fields})


@pytest.mark.parametrize(
    ("given", "mode"),
    [
        ({"story": "ACME-1"}, "story"),
        ({"epic": "acme-epic"}, "epic"),
        ({}, "all"),
        ({"story": "ACME-1", "mode": "story"}, "story"),
    ],
)
def test_a_launch_with_every_default_filled_works_what_it_names(given: dict[str, Any], mode: str) -> None:
    assert _groom_launch(given).launch_mode == mode


def test_mode_all_with_a_story_works_the_story() -> None:
    assert _groom_launch({"story": "ACME-1", "mode": "all"}).launch_mode == "story"
