"""The first reading of a story that comes back with defects still open."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv

from coder.story_line.stubs import _Agent, _Sub
from coder.story_line.test_dev_review import _defect
from workhorse_workflows.coder.review.value import ReviewOutcome
from workhorse_workflows.coder.story_line import Coder
from workhorse_workflows.coder.work_item import work


def test_the_first_reading_of_a_story_that_brought_open_defects_sends_what_it_finds_back_to_dev(
    epic: Callable[..., Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = epic()
    sub, run_env = _Sub(repo), env()
    old, new = _defect("STORY-1", 1), _defect("STORY-1", 2, "a product that does not exist passes")
    sub.reports = [
        ReviewOutcome(status="findings", defects=[new], closed=[old.id], of_build=True),
        ReviewOutcome(status="clean", closed=[new.id]),
    ]
    specify = sub._spec

    def brought(child: Any) -> Any:
        work.worklist(run_env.writer.run_dir).add([old])
        return specify(child)

    monkeypatch.setattr(sub, "_spec", brought)
    sub.install(monkeypatch)

    drive_flow(Coder(), run_env, _Agent())

    assert sub.calls == ["Spec", "Dev", "Review", "Dev", "Review", "Qa"], sub.calls
    [problem] = sub.calls_to("Dev")[1].work.problems
    assert "a product that does not exist passes" in problem, problem
