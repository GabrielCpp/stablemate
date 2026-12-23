"""When the churn limit lets a state run, and when it asks instead."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from unittest.mock import patch

import pytest

from workhorse.pyflow import Await, Continue, Done, Workflow
from workhorse.pyflow import park as pyflow_park
from workhorse.pyflow.engine import RunEnv

from workhorse_workflows.coder.churn_limit import churn_detector
from workhorse_workflows.coder.work_item import Item, Work


class Looping(Workflow):
    """A flow whose review always sends the work back to dev."""

    answers: int = 0

    def start(self) -> Continue:
        return Continue(None, self.dev, work=Work(item=Item(id="billing-12", kind="story")))

    @churn_detector(max=2, key=lambda work: work.item.id)
    def dev(self, work: Work) -> Continue:
        return Continue(None, self.review, work=work)

    def review(self, work: Work) -> Continue | Done:
        if work.note == "stop":
            return Done(work.problems)
        return Continue(None, self.dev, work=work.facing([*work.problems, "again"]))

    def operator(self, question: str, state: str, value: Work) -> Await:
        return Await(self.run_dir / "question.md", question, self.answered, state=state, value=value)

    def answered(self, state: str, value: Work) -> Continue:
        return Continue(None, getattr(self, state), work=value.told("stop"))


def test_a_state_past_its_limit_asks_the_operator_and_resumes_with_a_fresh_count(
    env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    asked: list[str] = []

    def answered(path: Path, **kwargs: Any) -> None:
        asked.append(path.read_text(encoding="utf-8"))
        path.write_text("STATUS: ANSWERED\n\ngo on\n", encoding="utf-8")

    with patch.object(pyflow_park, "wait_for_answer", answered):
        result = drive_flow(Looping(), env(), None)

    assert len(asked) == 1
    assert "dev was entered 2 times for billing-12 and still came back" in asked[0]
    assert result == ["again", "again"]


def test_each_key_has_its_own_count(tmp_path: Path) -> None:
    class Flow:
        run_dir = tmp_path

        @churn_detector(max=1, key=lambda work: work.item.id)
        def dev(self, work: Work) -> str:
            return work.item.id

        def operator(self, question: str, state: str, value: Work) -> None:
            raise AssertionError(question)

    flow = Flow()
    assert flow.dev(Work(item=Item(id="a", kind="story"))) == "a"
    assert flow.dev(Work(item=Item(id="b", kind="story"))) == "b"


def test_an_entry_cut_before_the_state_returns_is_not_counted(tmp_path: Path) -> None:
    class Flow:
        run_dir = tmp_path
        cut = True

        @churn_detector(max=1, key=lambda work: work.item.id)
        def dev(self, work: Work) -> str:
            if self.cut:
                raise KeyboardInterrupt
            return work.item.id

        def operator(self, question: str, state: str, value: Work) -> None:
            raise AssertionError(question)

    flow = Flow()
    work = Work(item=Item(id="a", kind="story"))
    for _ in range(2):
        with pytest.raises(KeyboardInterrupt):
            flow.dev(work)
    flow.cut = False
    assert flow.dev(work) == "a"
