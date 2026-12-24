"""A story reads and writes only the Python book, and no markdown book page."""
from __future__ import annotations

from pathlib import Path

import pytest
from workhorse.templates import render

from workhorse_workflows.coder.role import role

CODER = Path(role.__file__).resolve().parent.parent
PROMPTS = (
    "spec/prompts/specify-story.md",
    "qa/prompts/qa-book.md",
    "dev/prompts/_dev-inputs.md",
    "dev/prompts/_dev-scope.md",
)
BOOK_PATHS = ["services/api/journeys/publish.py"]


def _rendered(prompt: str, tmp_path: Path, with_skill: bool, **args: object) -> str:
    repo = tmp_path / "repo"
    if with_skill:
        skill = repo / ".claude/skills/ostler-book/SKILL.md"
        skill.parent.mkdir(parents=True)
        _ = skill.write_text("---\nname: ostler-book\n---\n", encoding="utf-8")
    (repo / ".git").mkdir(parents=True, exist_ok=True)
    base = {
        "_node_cwd": str(repo),
        "spec_dir": "specs/STORY-1",
        "services": ["api"],
        "story_services": ["api"],
        "book_services": ["api"],
        "service_package": "services",
        "service_books": str(tmp_path / "repo" / "services"),
        "spec_book_paths": BOOK_PATHS,
        "opening_brief": "",
        "report": "",
        "operator_context": "",
    }
    return render(prompt, base | args, CODER)


@pytest.mark.parametrize("with_skill", [True, False])
@pytest.mark.parametrize("prompt", PROMPTS)
def test_no_prompt_of_the_book_only_path_names_the_markdown_book(
    prompt: str, with_skill: bool, tmp_path: Path
) -> None:
    text = _rendered(prompt, tmp_path, with_skill)

    assert "docs/services" not in text
    assert "ostler doctor" not in text
    assert "ostler-okf" not in text


def test_the_spec_prompt_ends_on_the_book_check_and_says_the_claims_are_red_until_the_build(
    tmp_path: Path,
) -> None:
    text = _rendered("spec/prompts/specify-story.md", tmp_path, True)

    assert "ostler book check services.<name>" in text
    assert "expected to fail against\nthe current app until the build" in text
    assert "Write no markdown page" not in text


def test_the_dev_scope_names_the_book_only_when_a_service_has_one(tmp_path: Path) -> None:
    booked = _rendered("dev/prompts/_dev-scope.md", tmp_path / "booked", True)
    unbooked = _rendered("dev/prompts/_dev-scope.md", tmp_path / "unbooked", False, book_services=[])

    assert "## The book" in booked
    assert "## The book" not in unbooked


def test_the_builder_corrects_a_page_of_its_story_that_a_criterion_contradicts(tmp_path: Path) -> None:
    scope = " ".join(_rendered("dev/prompts/_dev-scope.md", tmp_path / "scope", True).split())
    inputs = " ".join(_rendered("dev/prompts/_dev-inputs.md", tmp_path / "inputs", True).split())

    assert "A sentence of an existing one that a criterion contradicts is yours to correct in place" in scope
    assert "except a sentence of this story's own `decisions/` pages that a criterion contradicts" in inputs


def test_the_dev_prompt_lists_the_book_paths_as_the_spec(tmp_path: Path) -> None:
    text = _rendered("dev/prompts/_dev-inputs.md", tmp_path, True)

    assert "## The book is this story's spec (executable books)" in text
    assert "`services/api/journeys/publish.py`" in text


def test_the_book_seat_keeps_source_pointers_and_the_index_current(tmp_path: Path) -> None:
    text = _rendered("qa/prompts/qa-book.md", tmp_path, True)

    assert "`source=` pointers current" in text
