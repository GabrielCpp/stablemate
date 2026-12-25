"""Each tracked `.dot` diagram in `workflows/docs/` draws exactly the flow its registry declares."""
from __future__ import annotations

from pathlib import Path

import pytest

import workhorse_workflows
from workhorse.pyflow.dot import to_dot
from workhorse.pyflow.graph import FlowGraph, registry_graphs, state_graph
from workhorse.pyflow.registry import Registry
from workhorse.pyflow.workflow import Workflow
from workhorse_workflows.author.start.command import workflow as author_workflow
from workhorse_workflows.coder.dev.dev import Dev
from workhorse_workflows.coder.launch.command import workflow as coder_workflow
from workhorse_workflows.coder.qa.qa import Qa
from workhorse_workflows.coder.review.review import Review
from workhorse_workflows.coder.story_line.story_line import Coder

DOCS = Path(workhorse_workflows.__file__).parent.parent.parent / "docs"

REGISTRIES = (author_workflow, coder_workflow)

FLOWS = [(registry, graph) for registry in REGISTRIES for graph in registry_graphs(registry)]

REDRAW = "redraw every diagram with `make -C workflows diagrams`"


@pytest.mark.parametrize(
    ("registry", "graph"), FLOWS, ids=[f"{r.name}-{g.workflow}" for r, g in FLOWS]
)
def test_tracked_dot_matches_the_flow_it_documents(registry: Registry, graph: FlowGraph) -> None:
    tracked = DOCS / registry.name / f"{graph.workflow}.dot"
    assert tracked.is_file(), f"{tracked} is missing: {REDRAW}"
    assert tracked.read_text() == to_dot([graph], name=graph.workflow), f"{tracked} is stale: {REDRAW}"


@pytest.mark.parametrize("registry", REGISTRIES, ids=[r.name for r in REGISTRIES])
def test_every_tracked_diagram_draws_a_live_flow(registry: Registry) -> None:
    live = {f"{graph.workflow}.dot" for graph in registry_graphs(registry)}
    tracked = {path.name for path in (DOCS / registry.name).glob("*.dot")}
    assert tracked <= live, f"{sorted(tracked - live)} draw no flow: {REDRAW}"


@pytest.mark.parametrize("flow", [Coder, Dev, Qa, Review])
def test_every_arrow_of_a_story_says_why_it_is_taken(flow: type[Workflow]) -> None:
    unsaid = [f"{state.name} -> {edge.target or 'END'}" for state in state_graph(flow).states for edge in state.edges if not edge.reason]
    assert unsaid == []
