"""A state that returns to the state its caller names draws an arrow to each state a caller names."""

from __future__ import annotations

from typing import Any

from workhorse.pyflow import Continue, Done, Workflow
from workhorse.pyflow.dot import to_dot
from workhorse.pyflow.graph import state_graph

Transition = Any

class Asking(Workflow):
    stuck: bool = False
    cut: bool = False

    def start(self) -> Transition:
        if self.stuck:
            return Continue(None, self.operator, question="which?", state="start", value=1)
        return Continue(None, self.build)

    def build(self) -> Transition:
        if self.stuck:
            return self._ask("stuck", "build")
        if self.cut:
            return self._retry("build")
        return Done(None)

    def _ask(self, question: str, state: str) -> Transition:
        return Continue(None, self.operator, question=question, state=state, value=2)

    def _retry(self, state: str) -> Transition:
        return Continue(None, getattr(self, state))

    def operator(self, question: str, state: str, value: int) -> Transition:
        return Continue(None, getattr(self, state), value=value)


def test_a_return_to_the_state_a_caller_names_is_an_edge_to_each_named_state():
    graph = state_graph(Asking)
    operator = graph.state("operator")
    assert operator is not None
    assert sorted((edge.target, edge.dynamic) for edge in operator.edges) == [
        ("build", False),
        ("start", False),
    ]
    assert graph.unreachable() == ()


def test_a_helper_that_returns_to_the_state_it_is_handed_is_an_edge_to_that_state():
    build = state_graph(Asking).state("build")
    assert build is not None
    assert ("build", False) in {(edge.target, edge.dynamic) for edge in build.edges}


def test_the_diagram_names_no_getattr_once_every_return_resolves():
    assert "getattr" not in to_dot([state_graph(Asking)])


def _churn_gated(fn: Any) -> Any:
    fn.churn_gate = "operator"
    return fn


class Churning(Workflow):
    def start(self) -> Transition:
        return Continue(None, self.write)

    @_churn_gated
    def write(self) -> Transition:
        return Done(None)

    def operator(self, question: str, state: str) -> Transition:
        return Continue(None, getattr(self, state))


def test_a_churn_gate_returns_to_the_state_it_guards():
    operator = state_graph(Churning).state("operator")
    assert operator is not None
    assert [(edge.target, edge.dynamic) for edge in operator.edges] == [("write", False)]


def test_the_arrow_to_a_churn_gate_says_why_it_is_taken():
    write = state_graph(Churning).state("write")
    assert write is not None
    assert [edge.reason for edge in write.edges if edge.target == "operator"] == ["entered too many times"]
