"""The pre-QA implementation prompts must forbid hand-editing the story's status line."""
from __future__ import annotations

from pathlib import Path

import pytest

import workhorse_workflows
from workhorse_workflows.coder.dev.value import StoryStatusCheck

CODER = Path(workhorse_workflows.__file__).parent / "coder"

NO_STATUS_AUTHORITY = ("dev-build.md",)

UNAUTHORIZED = sorted(
    p for p in CODER.glob("*/prompts/*.md") if p.name in NO_STATUS_AUTHORITY
)

RULE = "Leave the story's `status:` line and its **Status** line as you found them. A gate reads both after your turn."


def _id(path: Path) -> str:
    return f"{path.parent.parent.name}/{path.stem}"


def test_every_named_prompt_exists() -> None:
    """A renamed or deleted prompt fails here instead of leaving the sweep with nothing to check."""
    assert sorted(p.name for p in UNAUTHORIZED) == sorted(NO_STATUS_AUTHORITY)


@pytest.mark.parametrize("prompt", UNAUTHORIZED, ids=_id)
def test_the_prompt_forbids_writing_the_story_status_line_and_names_the_gate(prompt: Path) -> None:
    assert RULE in " ".join(prompt.read_text(encoding="utf-8").split()), prompt


def test_the_dev_gate_defaults_to_dirty() -> None:
    """The claim the prompt makes is only true because this node exists and fails closed."""
    assert StoryStatusCheck().status == "dirty"
