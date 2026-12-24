"""A book claim no app could satisfy is corrected in the book, and does not stop the run."""
from __future__ import annotations

from pathlib import Path

from workhorse_workflows import coder


def test_the_builder_corrects_a_claim_no_app_could_meet() -> None:
    text = " ".join((Path(coder.__file__).parent / "dev/prompts/dev-build.md").read_text(encoding="utf-8").split())

    assert "A claim in the book that no app could turn green is the book's own mistake. Correct it there." in text
