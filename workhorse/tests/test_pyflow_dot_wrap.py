"""A long caption in the diagram wraps onto short lines, so a box grows down and the page stays narrow."""

from __future__ import annotations

from typing import Any

from workhorse.pyflow import Blueprint, Done, Workflow
from workhorse.pyflow.dot import to_dot
from workhorse.pyflow.graph import state_graph

Transition = Any

bp = Blueprint("kit")


@bp.node
def survey(logger: Any) -> None:
    """Read every story the planning graph holds and note which ones still miss an acceptance criterion."""


class Long(Workflow):
    def start(self) -> Transition:
        self.call(survey)
        return Done(None)


def test_a_long_step_caption_wraps_so_its_box_stays_narrow():
    dot = to_dot([state_graph(Long)])
    label = next(line for line in dot.splitlines() if "f0__start__0 [label=" in line)
    caption = label.split('label="', 1)[1].split('", ', 1)[0]
    assert len(caption.split("\\n")) > 2
    assert max(len(part) for part in caption.split("\\n")) <= 40
