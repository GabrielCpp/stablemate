"""A turn leaves the whole suites and the plays to the run, and no short clock stops the command it needs."""
from __future__ import annotations

from pathlib import Path

import pytest
from workhorse.templates import render

from workhorse_workflows import coder
from workhorse_workflows.coder.role.turn_limit import owner_profile

PROMPTS = (
    "dev/prompts/dev-build.md",
    "dev/prompts/dev-follow-up.md",
    "review/prompts/review.md",
    "review/prompts/review-branch.md",
)


def _rendered(prompt: str, tmp_path: Path, **args: object) -> str:
    (tmp_path / ".git").mkdir(exist_ok=True)
    base = {
        "_node_cwd": str(tmp_path),
        "services": ["api"],
        "book_services": ["api"],
        "service_books": "services",
        "service_package": "services",
    }
    return " ".join(render(prompt, base | args, Path(coder.__file__).parent).split())


@pytest.mark.parametrize("lane_name", ["dev", "review", "qa", "ci", "author"])
def test_every_lane_has_the_time_for_a_slow_build(lane_name: str) -> None:
    assert owner_profile(lane_name).command_timeout_s == 1500


@pytest.mark.parametrize("prompt", PROMPTS)
def test_a_prompt_leaves_the_long_checks_to_the_run_and_allows_a_slow_build(prompt: str, tmp_path: Path) -> None:
    text = _rendered(prompt, tmp_path)

    assert "The whole suites and the whole play of a book are the run's own steps" in text
    assert "A slow command that the work needs, such as a full build, is fine" in text


def test_the_build_prompt_plays_its_own_journeys_and_leaves_the_rest_to_the_run(tmp_path: Path) -> None:
    text = _rendered("dev/prompts/dev-build.md", tmp_path)

    assert "The run then runs every check the touched services declare and plays the book" in text
    assert "smoke" not in text
    assert "play the journeys you wrote or changed, and no others" in text
    assert "ostler book run services.<name> --copy <copy> --fresh-data --partial --journey <Journey>" in text
    assert "ostler env down --copy <copy>" in text
