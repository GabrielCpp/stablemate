"""The seat's coverage plan is part of its turn: a turn without it goes back."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from workhorse.pyflow.engine import RunEnv

from coder.book_qa.test_flow import _Agent, _Book, _flow, _spec_dir, _Stack, book, lane, stack

__all__ = ["book", "lane", "stack"]


class _LateCoverage(_Agent):
    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        reply = super().__call__(node, ctx, *args, **kwargs)
        if len(self.calls) == 1:
            (_spec_dir() / "qa-coverage.md").unlink()
        return reply


def test_a_book_turn_that_writes_no_coverage_plan_goes_back_to_the_seat(
    lane: Path,
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    """The seat deletes its plan on the first turn, so the check sends it back with the file name."""
    book()
    agent = _LateCoverage(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.counts() == {"qa-book": 2}, agent.counts()
    assert "qa-coverage.md" in agent.args[1]["report"], agent.args[1]["report"]
