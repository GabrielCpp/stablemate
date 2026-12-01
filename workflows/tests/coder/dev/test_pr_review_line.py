"""The PR body reads each delivered story's review line from the story's own spec dir."""
from __future__ import annotations

from pathlib import Path

from workhorse._vendor.stablemate_core import config as core_config

from coder.dev.story import STORY
from workhorse_workflows.coder.main.nodes.pr import _review_lines
from workhorse_workflows.coder.shared.schemas.review import ReviewReport, StoryReview

TOP = "Read by stablemate-brief on claude (high): 2 confirmed, 2 closed, 0 declined and accepted, 0 open."


def test_the_line_is_read_from_the_review_json_in_the_story_spec_dir(docs: Path) -> None:
    spec = core_config.ensure_artifacts_repo() / "specs" / STORY
    spec.mkdir(parents=True)
    review = StoryReview(summary=TOP, report=ReviewReport(status="clean"))
    (spec / "review.json").write_text(review.model_dump_json(), encoding="utf-8")

    assert _review_lines(docs, [STORY, "STORY-2"]) == {STORY: TOP}
