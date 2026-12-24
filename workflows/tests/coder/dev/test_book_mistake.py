"""A book claim no app could satisfy is corrected in the book, and does not stop the run."""
from __future__ import annotations

from pathlib import Path

from workhorse.templates import render

from workhorse_workflows import coder

def test_the_builder_corrects_a_claim_no_app_could_meet() -> None:
    text = " ".join((Path(coder.__file__).parent / "dev/prompts/dev-build.md").read_text(encoding="utf-8").split())

    assert "A claim in the book that no app could turn green is the book's own mistake. Correct it there." in text


def test_the_book_turn_corrects_a_step_no_app_could_meet(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    args = {
        "_node_cwd": str(tmp_path),
        "service_books": "services",
        "service_package": "services",
        "base_reds": [{"service": "api", "journey": "", "report": "api.md"}],
    }
    text = " ".join(render("qa/prompts/qa-book.md", args, Path(coder.__file__).parent).split())

    assert "A step is the book's own mistake when no app could turn it green" in text
