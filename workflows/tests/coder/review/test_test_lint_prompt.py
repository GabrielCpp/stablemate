"""The checker lints and type-checks every test file it writes before the run commits it."""
from __future__ import annotations

from pathlib import Path

import pytest
from workhorse.runner.backends.null import NullBackend
from workhorse.runner.ladder import AgentRunner
from workhorse.runner.spec import AgentNode

from workhorse_workflows import coder

CODER = Path(coder.__file__).parent


@pytest.mark.parametrize("prompt", ["review/prompts/review.md", "review/prompts/review-branch.md"])
def test_checker_prompts_require_linting_written_test_files(prompt: str) -> None:
    node = AgentNode(type="agent", id="checker", prompt=prompt, timeout=420.0)
    rendered = " ".join(AgentRunner(backend=NullBackend()).render(node, {}, CODER).prompt.split())

    assert "Run the repository's linter and type checker on each test file you wrote or edited" in rendered
