"""A turn leaves the whole suites and the plays to the run, and no short clock stops the command it needs."""
from __future__ import annotations

from pathlib import Path

import pytest
from workhorse.templates import render

from workhorse_workflows import coder
from workhorse_workflows.coder.role.turn_limit import owner_profile

PROMPTS = (
    "dev/prompts/dev-plan.md",
    "dev/prompts/dev-build.md",
    "dev/prompts/dev-follow-up.md",
    "spec/prompts/specify-story.md",
    "review/prompts/review-read.md",
    "review/prompts/review-verify.md",
    "qa/prompts/qa-book.md",
)


def _rendered(prompt: str, tmp_path: Path, **args: object) -> str:
    (tmp_path / ".git").mkdir(exist_ok=True)
    base = {
        "_node_cwd": str(tmp_path),
        "services": ["api"],
        "book_services": ["api"],
        "service_books": "services",
        "service_package": "services",
        "spec_book_paths": ["services/api/publish.py"],
    }
    return " ".join(render(prompt, base | args, Path(coder.__file__).parent).split())


@pytest.mark.parametrize("lane_name", ["dev", "review", "spec", "qa", "ci", "author"])
def test_every_lane_has_the_time_for_a_slow_build(lane_name: str) -> None:
    assert owner_profile(lane_name).command_timeout_s == 1500


@pytest.mark.parametrize("prompt", PROMPTS)
def test_a_prompt_leaves_the_long_checks_to_the_run_and_allows_a_slow_build(prompt: str, tmp_path: Path) -> None:
    text = _rendered(prompt, tmp_path)

    assert "The whole suites and the plays of a book are the run's own steps" in text
    assert "A slow command that the work needs, such as a full build, is fine" in text


def test_the_build_prompt_leaves_the_whole_suites_and_the_plays_to_the_run(tmp_path: Path) -> None:
    text = _rendered("dev/prompts/dev-build.md", tmp_path)

    assert "The run then runs every check each touched service declares, all of them" in text
    assert "smoke" not in text
    assert "ostler book run" not in text


def test_the_book_prompt_leaves_the_plays_to_the_run(tmp_path: Path) -> None:
    text = _rendered("qa/prompts/qa-book.md", tmp_path)

    assert "`ostler book run" not in text
    assert "Play nothing yourself" in text
