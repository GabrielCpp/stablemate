"""QA commits what it wrote itself, and leaves what was dirty before it."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from workhorse.pyflow.engine import RunEnv

import pytest

from coder.qa.test_flow import _Agent, _Book, _flow, _Stack, book_nodes, lane, stack

__all__ = ["lane", "stack"]


class _Reporting(_Book):
    """A book whose play leaves a report in the repository."""

    def __call__(self, argv: list[str], cwd: Any = None, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if "run" in argv:
            Path("report.md").write_text("# Report\n", encoding="utf-8")
        return super().__call__(argv, cwd, **kwargs)


def test_a_refused_pass_commits_what_its_play_wrote_and_leaves_an_earlier_edit_uncommitted(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    monkeypatch: pytest.MonkeyPatch,
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    monkeypatch.setattr(book_nodes, "run_tool", _Reporting())
    (lane / "draft.txt").write_text("mine\n", encoding="utf-8")

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "refix", result
    assert "report.md" in git(lane, "show", "--name-only", "--format=", "HEAD").stdout
    assert git(lane, "status", "--porcelain", "-uall").stdout == "?? draft.txt\n"
