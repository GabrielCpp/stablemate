from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv

from coder.qa.test_flow import _Agent, _Book, _flow, _spec_dir, book, lane, stack
from workhorse_workflows.coder.qa.check import CHECK_FILE, CheckRecord
from workhorse_workflows.coder.work_item.story import story_criteria

__all__ = ["book", "lane", "stack"]

pytestmark = pytest.mark.usefixtures("stack")


def test_read_books_bounce_calls_read_check_once(
    lane: Path,
    book: Any,
    env: Any,
    drive_flow: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    held: _Book = book(check=(1,))
    spec = _spec_dir()
    spec.mkdir(parents=True, exist_ok=True)
    story = next(spec.parent.glob("story.md"))
    criteria = story_criteria(logging.getLogger("test"), str(story)).criteria
    (spec / CHECK_FILE).write_text(
        CheckRecord(closed=True, criteria=criteria).model_dump_json(),
        encoding="utf-8",
    )

    with caplog.at_level(logging.INFO):
        result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "refix"
    assert result.checked is True
    assert held.argv["run"] == []
    messages = [
        rec.getMessage()
        for rec in caplog.records
        if "a checker already judged this story and left" in rec.getMessage()
    ]
    assert len(messages) == 1
