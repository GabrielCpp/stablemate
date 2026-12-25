"""A diagram says which session each agent turn runs on, and whether the turn creates it or reuses it."""
from __future__ import annotations

from typing import Any

import pytest

from workhorse.pyflow import Continue, Done, Registry, Workflow
from workhorse.pyflow.dot import to_dot
from workhorse.pyflow.graph import registry_graphs, state_graph
from workhorse.pyflow.turn_session import TurnSession

Transition = Any


def chain_of(slug: str) -> str:
    return f"story:{slug}"


def options(session: str) -> dict[str, Any]:
    return {"power": "high", "session": session}


def clean_options(flow: Workflow, key: str) -> dict[str, Any]:
    flow.reset_session(key)
    return {"power": "high", "session": key}


class Turns(Workflow):
    slug: str = "one"

    @property
    def _key(self) -> str:
        return f"check:{self.slug}"

    def start(self) -> Transition:
        self.agent("alone.md", returns=str)
        return Continue(None, self.build)

    def build(self) -> Transition:
        chain = chain_of(self.slug)
        fresh = not self.chain_session(chain)
        seat: dict[str, Any] = {"session": chain}
        if fresh:
            self.agent("build.md", returns=str, **seat)
            return Continue(None, self.build)
        self.agent("repair.md", returns=str, **seat)
        return Continue(None, self.check)

    def check(self, note: str = "") -> Transition:
        if not note:
            self.reset_session(self._key)
        self.agent("check.md", returns=str, **options(self._key))
        return Continue(None, self.read)

    def read(self) -> Transition:
        self.agent("read.md", returns=str, **clean_options(self, "read"))
        return Continue(None, self.ship)

    def ship(self) -> Transition:
        self.agent("ship.md", returns=str, session=f"ship:{self.slug}")
        return Done(None)


class Parent(Workflow):
    def start(self) -> Transition:
        self.handoff(Turns)
        return Done(None)


@pytest.mark.parametrize(
    ("prompt", "session"),
    [
        ("alone.md", TurnSession()),
        ("build.md", TurnSession("opens", "story:…")),
        ("repair.md", TurnSession("continues", "story:…")),
        ("check.md", TurnSession("either", "check:…")),
        ("read.md", TurnSession()),
        ("ship.md", TurnSession("either", "ship:…")),
    ],
)
def test_a_turn_names_its_session_and_what_it_does_to_it(prompt: str, session: TurnSession):
    steps = [step for state in state_graph(Turns).states for step in state.steps]
    assert next(step for step in steps if step.name == prompt).session == session


def test_the_turn_that_creates_a_session_is_drawn_above_the_one_that_reuses_it():
    build = state_graph(Turns).state("build")
    assert build is not None
    assert build.prompts == ("build.md", "repair.md")


def test_the_drawing_tells_a_created_session_from_a_reused_one():
    lines = to_dot([state_graph(Turns)]).splitlines()
    built = next(line for line in lines if "build.md" in line)
    repaired = next(line for line in lines if "repair.md" in line)
    assert "CREATES session story:…" in built
    assert "REUSES session story:…" in repaired
    assert built.split("fillcolor=")[1] != repaired.split("fillcolor=")[1]


def test_a_handoff_lists_the_agent_turns_of_its_sub_flow():
    registry = Registry("kit")
    registry.add_flows(parent=Parent, turns=Turns)
    dot = to_dot(registry_graphs(registry)[:1])
    handoff = next(line for line in dot.splitlines() if "SUB-WORKFLOW Turns" in line)
    label = handoff.replace("\\n", " ")
    assert "AGENT build.md: CREATES session story:…" in label
    assert "AGENT repair.md: REUSES session story:…" in label
    assert "AGENT alone.md: NEW session each time" in label
