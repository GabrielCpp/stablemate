"""A story's line in the PR body carries its review's top line when the story has one."""
from __future__ import annotations

from workhorse_workflows.coder.main.nodes.pr import _pr_body

TOP = "Read by stablemate-brief on claude (high): 2 confirmed, 2 closed, 0 declined and accepted, 0 open."


def test_a_story_with_a_review_shows_its_line_and_one_without_keeps_the_bare_line() -> None:
    body = _pr_body(["STORY-1", "STORY-2"], reviews={"STORY-1": TOP})

    assert f"- `STORY-1`: {TOP}" in body, body
    assert "- `STORY-2`\n" in body + "\n", body


def test_a_stacked_body_keeps_the_line_and_names_the_parent() -> None:
    body = _pr_body(["STORY-1"], stacked_on="feat/parent", reviews={"STORY-1": TOP})

    assert f"- `STORY-1`: {TOP}" in body, body
    assert "Stacked on `feat/parent`." in body, body
