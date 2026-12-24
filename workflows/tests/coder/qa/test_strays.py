"""A product file a QA turn leaves changed is caught right after the turn, so it costs no replay."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from coder.qa.test_flow import _Agent, _Book, _flow, _Stack, book, lane, stack

__all__ = ["book", "lane", "stack"]


def test_a_file_the_review_leaves_goes_back_to_the_review_and_replays_nothing(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., Any], drive_flow: Callable[..., Any]
) -> None:
    scripted = book()
    stray = lane / "notes.json"
    turns: list[int] = []

    def leave_then_remove() -> None:
        turns.append(1)
        stray.write_text("{}", encoding="utf-8") if len(turns) == 1 else stray.unlink()

    agent = _Agent(lane, on_review=leave_then_remove)
    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert len(agent.review_args) == 2
    assert "`notes.json`" in agent.review_args[1]["report"], agent.review_args[1]["report"]
    assert agent.calls == ["qa-book"], agent.calls
    assert len(scripted.argv["run"]) == 1, scripted.argv["run"]
