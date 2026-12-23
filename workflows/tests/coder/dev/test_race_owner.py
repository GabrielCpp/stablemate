"""A build turn learns whose race a come-and-go gate is before it changes code for it."""
from __future__ import annotations

from pathlib import Path

import pytest
from workhorse.runner.backends.null import NullBackend
from workhorse.runner.ladder import AgentRunner
from workhorse.runner.spec import AgentNode

from workhorse_workflows import coder

GATE_RUNNING_PROMPTS = ("dev/prompts/dev-implement.md", "dev/prompts/dev-repair.md")


@pytest.mark.parametrize("prompt", GATE_RUNNING_PROMPTS)
def test_a_race_the_story_did_not_make_is_filed_and_not_chased(prompt: str) -> None:
    node = AgentNode(type="agent", id="owner", prompt=prompt, timeout=420.0)
    text = AgentRunner(backend=NullBackend()).render(node, {}, Path(coder.__file__).parent).prompt
    flat = " ".join(text.split())

    assert "the commit this story started from" in flat
    assert "File it with `ostler backlog add`" in flat
    assert "Every other test still does." in flat
    assert "Rerun nothing until it is fixed" in flat
