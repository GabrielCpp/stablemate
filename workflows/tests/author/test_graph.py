"""The diagram of every author flow gives each transition its reason."""
from __future__ import annotations

from pathlib import Path

import pytest
from workhorse.pyflow.graph import state_graph

from workhorse_workflows import author
from workhorse_workflows.author.start.command import workflow


@pytest.mark.parametrize("name", sorted(workflow.flows))
def test_no_transition_has_an_empty_reason(name: str) -> None:
    graph = state_graph(workflow.flows[name], workflow_dir=Path(author.__file__).parent)
    edges = [(node.name, edge) for node in graph.states for edge in node.edges if not edge.binds]
    assert edges
    assert all(edge.reason.strip() for _, edge in edges), [s for s, e in edges if not e.reason.strip()]
