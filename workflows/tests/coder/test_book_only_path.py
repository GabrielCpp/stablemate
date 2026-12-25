"""A story reads and writes only the Python book, and no markdown book page."""
from __future__ import annotations

from pathlib import Path

import pytest
from workhorse.templates import render

from workhorse_workflows.coder.role import role

CODER = Path(role.__file__).resolve().parent.parent
PROMPTS = (
    "review/prompts/review.md",
    "dev/prompts/dev-build.md",
)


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


def test_the_builder_writes_the_book_only_when_a_service_has_one(tmp_path: Path) -> None:
    booked = _rendered("dev/prompts/dev-build.md", tmp_path / "booked", True)
    unbooked = _rendered("dev/prompts/dev-build.md", tmp_path / "unbooked", False, book_services=[])

    assert "ostler book check services.<name>" in booked
    assert "ostler book check" not in unbooked


def test_the_builder_corrects_a_page_of_its_story_that_a_criterion_contradicts(tmp_path: Path) -> None:
    text = " ".join(_rendered("dev/prompts/dev-build.md", tmp_path, True).split())

    assert "Correct a sentence there that a criterion contradicts" in text


def test_the_builder_points_the_book_at_the_code_it_wrote(tmp_path: Path) -> None:
    text = _rendered("dev/prompts/dev-build.md", tmp_path, True)

    assert "lines in `SOURCES` name every file and function you changed" in text
