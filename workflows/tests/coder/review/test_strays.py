"""A product file the checker's turn leaves changed is caught right after the turn."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from coder.qa.test_flow import _Agent, _Book, _review, _Stack, book, lane, stack

__all__ = ["book", "lane", "stack"]


def test_a_file_the_checker_leaves_goes_back_to_the_checker(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., Any], drive_flow: Callable[..., Any]
) -> None:
    book()
    stray = lane / "notes.json"
    turns: list[int] = []

    def leave_then_remove() -> None:
        turns.append(1)
        stray.write_text("{}", encoding="utf-8") if len(turns) == 1 else stray.unlink()

    agent = _Agent(lane, on_turn=leave_then_remove)
    result = drive_flow(_review(), env(), agent)

    assert result.status == "passed", result
    assert len(agent.args) == 2
    assert "notes.json` is not a test" in agent.args[1]["report"], agent.args[1]["report"]
