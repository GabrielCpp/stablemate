"""A conflict between two rules that the end review reports reaches the operator, and the story goes on."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from workhorse import inbox
from workhorse.templates import render

from coder.qa.test_flow import REVIEWED, STORY, _Agent, _Book, _flow, _Stack, book, lane, stack
from workhorse_workflows.coder.qa.conflicts import tell_conflicts
from workhorse_workflows.coder.qa.value import RuleConflict
from workhorse_workflows.coder.role import role

__all__ = ["book", "lane", "stack"]

CONFLICT = {
    "criterion": 1,
    "higher": "product page `orders`: every fault is a link",
    "lower": "decision `faults`: a shared fault has no link",
    "app": "a shared fault shows no link, as the decision says",
}


def _messages(folder: Path) -> list[inbox.Message]:
    return [m for path in sorted(folder.rglob("inbox.jsonl")) for m in inbox.all_messages(path)]


def test_a_conflict_the_review_reports_reaches_the_operator_and_the_story_passes(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., Any], drive_flow: Callable[..., Any], tmp_path: Path
) -> None:
    book()
    result = drive_flow(_flow(), env(), _Agent(lane, reviews=({**REVIEWED, "conflicts": [CONFLICT]},)))

    assert result.status == "passed", result
    [message] = _messages(tmp_path)
    assert message.model_dump()["kind"] == "conflict"
    assert all(str(CONFLICT[side]) in message.body for side in ("higher", "lower", "app")), message.body
    assert STORY.lower() in message.body.lower(), message.body


def test_a_conflict_goes_to_the_launchs_inbox_once(tmp_path: Path) -> None:
    nested = tmp_path / "run" / "qa" / "_flow"
    nested.mkdir(parents=True)
    conflicts = [RuleConflict.model_validate(CONFLICT)]
    for _ in range(2):
        tell_conflicts(logging.getLogger("test"), str(nested), "a-story", conflicts)

    assert len(inbox.all_messages(tmp_path / "run" / "inbox.jsonl")) == 1
    assert not (nested / "inbox.jsonl").exists()


def test_another_conflict_in_a_later_pass_is_told_too(tmp_path: Path) -> None:
    run = tmp_path / "run"
    run.mkdir()
    for lower in ("decision `faults`: no link", "decision `drafts`: no draft"):
        tell_conflicts(logging.getLogger("test"), str(run), "a-story", [RuleConflict.model_validate({**CONFLICT, "lower": lower})])

    assert len(inbox.all_messages(run / "inbox.jsonl")) == 2


def test_the_review_is_handed_the_decisions_the_story_wrote_and_no_other(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., Any], drive_flow: Callable[..., Any],
    git: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    book()
    decisions = lane / "services" / "api" / "decisions"
    decisions.mkdir(parents=True, exist_ok=True)
    mine, older = decisions / "no-link.md", decisions / "older.md"
    mine.write_text(f"story: {STORY}\nstatus: accepted\n\nA shared fault has no link.\n", encoding="utf-8")
    older.write_text("story: none\nstatus: accepted\n\nKeys are short.\n", encoding="utf-8")
    git(lane, "add", "-A")
    git(lane, "commit", "-qm", "docs: decisions")
    agent = _Agent(lane)

    drive_flow(_flow(), env(), agent)

    assert agent.review_args[0]["written_decisions"] == [str(mine)], agent.review_args[0]["written_decisions"]
    coder = Path(role.__file__).resolve().parent.parent
    asked = agent.review_args[0]
    assert "approve nothing" in render("qa/prompts/qa-review.md", asked, coder)
    assert "another planned story delivers" in render("qa/prompts/qa-review.md", asked, coder)
    assert "approve nothing" not in render("qa/prompts/qa-review.md", asked | {"written_decisions": []}, coder)
