"""A book claim no app could satisfy goes to the book lane, and does not stop the run."""
from __future__ import annotations

from pathlib import Path

import pytest
from workhorse.templates import render

from workhorse_workflows import coder

RULE = "A red claim is the book's own mistake when no app could turn it green"
HEADING = "## Claims the book has wrong"


@pytest.mark.parametrize("prompt", ["dev-plan", "dev-build"])
def test_a_claim_no_app_could_meet_is_noted_and_not_a_block(prompt: str, tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    args = {
        "_node_cwd": str(tmp_path),
        "book_services": ["api"],
        "service_books": "services",
        "service_package": "services",
        "spec_book_paths": ["services/api/publish.py"],
    }
    text = " ".join(render(f"dev/prompts/{prompt}.md", args, Path(coder.__file__).parent).split())

    assert RULE in text
    assert f"Name that claim in `plan.md`, under `{HEADING}`" in text
    assert "Any other claim you cannot meet is a block that names the claim" in text
    assert "A claim in it you cannot meet is a block" not in text


def test_the_book_turn_reads_the_mistakes_the_build_listed(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    args = {
        "_node_cwd": str(tmp_path),
        "service_books": "services",
        "service_package": "services",
        "base_reds": [{"service": "api", "journey": "", "report": "api.md"}],
    }
    text = " ".join(render("qa/prompts/qa-book.md", args, Path(coder.__file__).parent).split())

    assert "A step is the book's own mistake when no app could turn it green" in text
    assert f"`plan.md` may list some under `{HEADING}`" in text
