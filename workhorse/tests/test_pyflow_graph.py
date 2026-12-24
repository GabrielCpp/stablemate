"""Tests for the state graph read off a Python workflow's source, and `--dry-run`."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pydantic import BaseModel

from workhorse.pyflow import (
    Await,
    Blueprint,
    Continue,
    Done,
    Registry,
    Workflow,
    WorkflowFailed,
    dry_run,
    resolves_prompt,
    state,
)
from workhorse.pyflow.dot import to_dot
from workhorse.pyflow.graph import (
    Edge,
    StateNode,
    Step,
    registry_graphs,
    state_graph,
)
from workhorse.pyflow.preflight import preflight


class RegistryAt(Registry):
    """A registry whose workflow directory a test can point at a temp dir."""

    at: Path | None = None

    def directory(self) -> Path:
        return self.at if self.at is not None else super().directory()

Transition = Any


class Report(BaseModel):
    verdict: str = ""


@dry_run(verdict="signed")
class Signed(Report):
    pass


bp = Blueprint("kit")


@bp.node
def measure(logger: Any, target: str) -> Report:
    """The verdict of measuring a target."""
    return Report(verdict=target)


class Sample(Workflow):
    """A machine with one branch, one loop, an await and a node call."""

    target: str = "acme"

    def start(self) -> Transition:
        report = self.call(measure, self.target)
        if report.verdict == "ok":
            return Continue(None, self.review, verdict=report.verdict)
        return Continue(None, self.retry, 1)

    def retry(self, attempt: int) -> Transition:
        if attempt > 3:
            return Done("gave up")
        return Continue(None, self.start)

    @state(aliases=["qa"])
    def review(self, verdict: str) -> Transition:
        found = self.agent("prompts/review.md", returns=Report)
        return Await("questions.md", found.verdict, self.finish, verdict=verdict)

    def finish(self, verdict: str) -> Transition:
        return Done(verdict)


class Orphan(Workflow):
    def start(self) -> Transition:
        return Done(None)

    def stranded(self) -> Transition:
        return Done(None)


class Dynamic(Workflow):
    def start(self) -> Transition:
        target = self.finish if self.run_id else self.start
        return Continue(None, target)

    def finish(self) -> Transition:
        return Done(None)


class Endless(Workflow):
    def start(self) -> Transition:
        return Continue(None, self.start)


class Factored(Workflow):
    """A machine whose seams live in private helpers, the way `research` factors them."""

    def start(self) -> Transition:
        self._record()
        return Continue(None, self.finish)

    def finish(self) -> Transition:
        self._ping()
        return Done(None)

    def _record(self) -> Report:
        self.call(measure, "acme")
        return self.agent("prompts/record.md", returns=Report)

    def _ping(self) -> None:
        self._pong()

    def _pong(self) -> None:
        self._ping()
        self.call(measure, "globex")


def _checks(flow: Workflow, state: str) -> Transition:
    flow.call(measure, "acme")
    _more_checks(flow)
    return Continue(None, getattr(flow, state))


def _more_checks(run: Workflow) -> None:
    run.agent("prompts/checks.md", returns=Report)
    _checks(run, "start")


class Shared(Workflow):
    """A machine whose steps live in functions that take the workflow."""

    def start(self) -> Transition:
        return _checks(self, "finish")

    def finish(self) -> Transition:
        return Done(None)


class Child(Workflow):
    """A flow a drain hands its rows to."""

    def start(self) -> Transition:
        return Done(None)


class Drains(Workflow):
    """A chunked drain into a state, the shape `self.pipeline` gives a state."""

    def start(self) -> Transition:
        return self.pipeline("finding", to=self.fix, n=3, mode="strict") or Continue(
            None, self.report
        )

    def fix(self, items: list[object], mode: str = "") -> Transition:
        self.agent("prompts/fix.md", returns=str, args={"i": items})
        return Continue(None, self.start)

    def report(self) -> Transition:
        return Done(None)


class DrainsToFlow(Workflow):
    """A chunked drain into a flow."""

    def start(self) -> Transition:
        return self.pipeline("finding", to=Child) or Done(None)


def _graph(cls: type[Workflow]):
    return state_graph(cls)


def _state(cls: type[Workflow], name: str) -> StateNode:
    """The named state, or a failure that says which one was missing."""
    node = _graph(cls).state(name)
    assert node is not None, name
    return node


def _edges(cls: type[Workflow], name: str) -> set[tuple[str, str]]:
    return {(edge.target, edge.kind) for edge in _state(cls, name).edges}




def test_both_arms_of_a_branch_become_edges():
    assert _edges(Sample, "start") == {("review", "continue"), ("retry", "continue")}


def test_a_done_is_an_edge_out_of_the_state_beside_its_other_edge():
    node = _state(Sample, "retry")
    assert _edges(Sample, "retry") == {("", "done"), ("start", "continue")}
    assert node.terminal
    assert not _state(Sample, "start").terminal


class Parent(Workflow):
    def start(self) -> Transition:
        return Done(self.handoff(Orphan))


class Reasoned(Workflow):
    """Every transition says why, one of them in a form the reader cannot print."""

    def start(self) -> Transition:
        if self.run_id:
            return Continue(None, self.hold, 1).because("a run id was given")
        why = "computed"
        return Continue(None, self.finish).because(f"no run id: {why}")

    def hold(self, attempt: int) -> Transition:
        return Await("q.md", "?", self.finish).because("someone must answer")

    def finish(self) -> Transition:
        return Done(None).because("nothing left to do")


class Converging(Workflow):
    """Two returns of one state lead to the same next state, one of them through an operator gate."""

    def start(self) -> Transition:
        if self.run_id:
            return Continue(None, self.finish, note="go").because("checked")
        return Await("q.md", "?", self.finish).because("parked")

    def finish(self, note: str = "") -> Transition:
        return Done(None)


class Helpers(Workflow):
    def start(self) -> Transition:
        return self._first() or self._second() or self._third() or Done(None).because("all helpers passed")

    def _first(self) -> Transition | None:
        return Continue(None, self.finish).because("the first helper stopped") if self.run_id else None

    def _second(self) -> Transition | None:
        return Continue(None, self.finish).because("the second helper stopped") if self.run_id else None

    def _third(self) -> Transition | None:
        return Continue(None, self.finish).because("the third helper stopped") if self.run_id else None

    def finish(self) -> Transition:
        return Done(None).because("finished")


def test_every_helper_edge_keeps_its_reason_however_often_the_graph_is_read():
    bare = {(e.target, e.kind) for _ in range(300) for e in _state(Helpers, "start").edges if not e.reason}

    assert bare == set()


def test_a_chained_because_is_read_as_the_edge_reason():
    start = {(e.target, e.kind, e.reason) for e in _state(Reasoned, "start").edges}
    assert start == {("hold", "continue", "a run id was given"), ("finish", "continue", "")}
    assert _state(Reasoned, "hold").edges == (
        Edge(target="finish", kind="await", reason="someone must answer"),
    )
    assert [(e.kind, e.reason) for e in _state(Reasoned, "finish").edges] == [
        ("done", "nothing left to do")
    ]


def test_dot_prefers_the_reason_over_parameter_names():
    dot = to_dot([_graph(Reasoned)])
    assert 'f0__start -> f0__hold [label="a run id was given", tooltip="attempt"]' in dot
    assert 'label="attempt"' not in dot
    assert 'f0__finish -> f0____end [label="nothing left to do", color=darkgoldenrod]' in dot


def test_an_await_edge_is_read_from_the_third_argument():
    assert _edges(Sample, "review") == {("finish", "await")}


def test_edge_labels_name_the_parameters_the_transition_binds():
    start = _state(Sample, "start")
    by_target = {edge.target: edge.params for edge in start.edges}
    assert by_target["review"] == ("verdict",)
    assert by_target["retry"] == ("attempt",)


def test_node_calls_and_prompt_paths_are_collected():
    graph = _graph(Sample)
    assert _state(Sample, "start").calls == ("measure",)
    assert _state(Sample, "review").prompts == ("prompts/review.md",)
    assert graph.prompts() == (("review", "prompts/review.md"),)


def test_a_seam_inside_a_private_helper_is_attributed_to_the_state():
    graph = _graph(Factored)
    assert _state(Factored, "start").calls == ("measure",)
    assert _state(Factored, "start").prompts == ("prompts/record.md",)
    assert {node.name for node in graph.states} == {"start", "finish"}
    assert graph.prompts() == (("start", "prompts/record.md"),)


def test_a_step_in_a_function_that_takes_the_workflow_belongs_to_the_state():
    assert _state(Shared, "start").calls == ("measure",)
    assert _state(Shared, "start").prompts == ("prompts/checks.md",)
    assert _edges(Shared, "start") == {("finish", "continue")}


def test_a_pipeline_shows_both_the_another_chunk_edge_and_its_state_target():
    edges = {(e.target, e.reason): e for e in _state(Drains, "start").edges}
    assert ("start", "another chunk") in edges
    assert edges[("fix", "drain target")].params == ("items", "mode")
    assert ("report", "") in edges
    assert not edges[("fix", "drain target")].dangling


def test_a_pipeline_into_a_flow_is_a_handoff_step():
    node = _state(DrainsToFlow, "start")
    assert [(s.kind, s.name) for s in node.steps] == [("handoff", "Child")]
    assert ("start", "continue") in _edges(DrainsToFlow, "start")


def test_the_state_a_pipeline_drains_into_is_reachable():
    assert "fix" in _graph(Drains).reachable()
    assert _graph(Drains).unreachable() == ()


def test_an_agent_inside_a_pipeline_target_is_still_a_step():
    assert _state(Drains, "fix").prompts == ("prompts/fix.md",)


class Ternary(Workflow):
    """A state whose prompt is chosen in the call itself."""

    def start(self, repair: bool = False) -> Transition:
        self.agent(
            "prompts/repair.md" if repair else "prompts/review.md", returns=str
        )
        return Done(None)

    def mystery(self, which: str = "") -> Transition:
        self.agent(which, returns=str)
        return Done(None)


REVIEW_PROMPT = "prompts/review.md"
PROMPTS_BY_MODE = {"repair": "prompts/repair.md", "review": REVIEW_PROMPT}


class Named(Workflow):
    """A state whose prompt is a module constant, or picked from a module mapping."""

    def start(self) -> Transition:
        self.agent(REVIEW_PROMPT, returns=str)
        return Done(None)

    def pick(self, mode: str = "review") -> Transition:
        self.agent(PROMPTS_BY_MODE[mode], returns=str)
        return Done(None)

    def fixed(self) -> Transition:
        self.agent(PROMPTS_BY_MODE["repair"], returns=str)
        return Done(None)


def test_a_prompt_named_by_a_module_constant_is_its_value():
    assert _state(Named, "start").prompts == ("prompts/review.md",)


def test_a_prompt_picked_from_a_module_mapping_is_each_of_its_values():
    assert _state(Named, "pick").prompts == ("prompts/repair.md", "prompts/review.md")


def test_a_prompt_picked_by_a_constant_key_is_that_key_s_value():
    assert _state(Named, "fixed").prompts == ("prompts/repair.md",)


def _review_or_repair(cls: type, role: str) -> str:
    del cls
    return f"prompts/{role}.md"


class Picked(BaseModel):
    prompt: str
    run_id: str


@resolves_prompt(_review_or_repair)
def pick_turn(flow: Workflow, role: str) -> Picked:
    """The prompt a role renders, with the flow's run id as its body argument."""
    return Picked(prompt=f"prompts/{role}.md", run_id=flow.run_id)


class Resolved(Workflow):
    """A state whose prompt comes out of a helper it binds a local to."""

    def start(self) -> Transition:
        turn = pick_turn(self, "review")
        self.agent(turn.prompt, returns=str)
        return Done(None)


class Chosen(Workflow):
    """A state that binds its local to one of two resolver calls."""

    def start(self) -> Transition:
        turn = pick_turn(self, "repair") if self.run_id else pick_turn(self, "review")
        self.agent(turn.prompt, returns=str)
        return Done(None)


class ChosenOfThree(Workflow):
    """A state that binds its local to one of three resolver calls."""

    def start(self) -> Transition:
        turn = (
            pick_turn(self, "repair")
            if self.run_id
            else pick_turn(self, "review")
            if self.run_id
            else pick_turn(self, "plan")
        )
        self.agent(turn.prompt, returns=str)
        return Done(None)


class Unbound(Workflow):
    """A state that reads the helper's result without binding the call to a local."""

    def mend(self) -> Transition:
        prompt = pick_turn(self, "repair").prompt
        self.agent(prompt, returns=str)
        return Done(None)


def test_a_prompt_bound_through_a_resolver_is_the_path_it_resolves():
    assert _state(Resolved, "start").prompts == ("prompts/review.md",)
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "prompts").mkdir()
        (Path(tmp) / "prompts" / "review.md").write_text("hi")
        assert preflight([_graph(Resolved)], Path(tmp)) == []


def test_a_local_bound_to_a_ternary_of_resolver_calls_is_each_arm_s_path():
    assert _state(Chosen, "start").prompts == ("prompts/repair.md", "prompts/review.md")


def test_a_local_bound_to_a_nested_ternary_of_resolver_calls_is_each_arm_s_path():
    assert _state(ChosenOfThree, "start").prompts == (
        "prompts/repair.md",
        "prompts/review.md",
        "prompts/plan.md",
    )


def test_a_resolver_result_read_without_a_binding_is_still_a_problem():
    node = _state(Unbound, "mend")
    assert node.prompts == ()
    assert node.steps == (Step("agent", "?", "prompt", dynamic=True),)


def test_every_arm_of_a_prompt_ternary_is_a_step():
    assert _state(Ternary, "start").prompts == ("prompts/repair.md", "prompts/review.md")


def test_a_prompt_the_source_cannot_name_is_a_step_and_a_problem():
    node = _state(Ternary, "mystery")
    assert node.prompts == ()
    assert node.steps == (Step("agent", "?", "which", dynamic=True),)
    problems = preflight([_graph(Ternary)])
    assert any("cannot name (which)" in p for p in problems), problems


def test_helpers_that_call_each_other_do_not_loop_the_reader():
    assert _state(Factored, "finish").calls == ("measure",)


def test_an_alias_is_never_a_second_state():
    names = {node.name for node in _graph(Sample).states}
    assert "review" in names
    assert "qa" not in names


def test_a_target_the_source_cannot_name_is_reported_as_dynamic():
    edges = _state(Dynamic, "start").edges
    assert len(edges) == 1
    assert edges[0].dynamic
    assert _graph(Dynamic).unreachable() == ("finish",)


def test_reachability_finds_the_state_nothing_transitions_to():
    assert _graph(Orphan).unreachable() == ("stranded",)
    assert _graph(Sample).unreachable() == ()




def test_preflight_is_quiet_when_every_prompt_resolves():
    with tempfile.TemporaryDirectory() as tmp:
        prompts = Path(tmp) / "prompts"
        prompts.mkdir()
        (prompts / "review.md").write_text("hi")
        assert preflight([_graph(Sample)], Path(tmp)) == []


def test_preflight_names_the_prompt_that_does_not_exist():
    with tempfile.TemporaryDirectory() as tmp:
        problems = preflight([_graph(Sample)], Path(tmp))
    assert len(problems) == 1, problems
    assert "prompts/review.md" in problems[0]
    assert "review" in problems[0]


def test_preflight_reports_an_unreachable_state():
    problems = preflight([_graph(Orphan)])
    assert any("stranded" in p and "unreachable" in p for p in problems), problems


def test_preflight_reports_a_machine_that_cannot_terminate():
    problems = preflight([_graph(Endless)])
    assert any("Done" in p for p in problems), problems


def test_preflight_reports_a_transition_to_something_that_is_not_a_state():
    class Broken(Workflow):
        def start(self) -> Transition:
            return Continue(None, self.output)  # ty: ignore[missing-argument]  # pyright: ignore[reportCallIssue, reportArgumentType]

        def finish(self) -> Transition:
            return Done(None)

    problems = preflight([_graph(Broken)])
    assert any("not a state" in p for p in problems), problems




_SAMPLE: Registry | None = None


def _sample_registry() -> Registry:
    """The one registry that owns `Sample`/`Orphan`, built once for the whole module."""
    global _SAMPLE
    if _SAMPLE is None:
        registry = Registry("acme").add_blueprints(bp)
        registry.entry_point(Sample)
        registry.add_flows(orphan=Orphan)
        _SAMPLE = registry
    return _SAMPLE


def test_registry_graphs_render_each_class_once_with_all_its_flow_names():
    graphs = registry_graphs(_sample_registry())
    assert [g.workflow for g in graphs] == ["Sample", "Orphan"]
    assert graphs[0].names == ("default",)
    assert graphs[1].label == "orphan"


def test_dot_renders_one_cluster_per_flow_with_live_names_only():
    dot = to_dot(registry_graphs(_sample_registry()), name="acme")
    assert dot.startswith("digraph acme {")
    assert dot.count("\n  subgraph cluster_") == 3
    assert "START" in dot
    assert '"qa' not in dot
    assert "review" in dot


def test_dot_draws_a_state_as_the_chain_of_steps_it_runs():
    """A state's box holds one bubble per seam, in source order, captioned with what the author wrote about it; transitions leave the last bubble and enter the first."""
    dot = to_dot([_graph(Factored)])
    assert "subgraph cluster_f0__start {" in dot
    assert 'f0__start__0 [label="measure' in dot
    assert 'f0__start__1 [label="record.md", shape=note' in dot
    assert "f0__start__0 -> f0__start__1 [style=invis]" in dot
    assert "gray40" not in dot
    assert "f0__start__1 -> f0__finish__0 [ltail=cluster_f0__start, lhead=cluster_f0__finish]" in dot
    assert "f0____start -> f0__start__0 [lhead=cluster_f0__start]" in dot
    plain = to_dot([_graph(Reasoned)])
    assert "cluster_f0__hold" not in plain
    assert 'f0__hold [label="hold"]' in plain


def test_a_step_carries_the_docstring_line_or_the_prompt_title(tmp_path: Path):
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / "review.md").write_text("---\nagent: x\n---\n\n# Review the thing\n")
    graph = state_graph(Sample, workflow_dir=tmp_path)
    review = graph.state("review")
    assert review is not None
    assert [(s.kind, s.file, s.summary) for s in review.steps] == [
        ("agent", "review.md", "Review the thing")
    ]
    start = graph.state("start")
    assert start is not None and start.steps[0].summary == "The verdict of measuring a target."
    review = _state(Sample, "review")
    assert review.steps == (Step("agent", "prompts/review.md"),)


def test_dot_marks_an_await_edge_and_keeps_bound_parameters_in_a_tooltip():
    dot = to_dot([_graph(Sample)])
    assert "style=dashed" in dot
    assert 'tooltip="verdict"' in dot
    assert 'label="verdict"' not in dot


def test_two_returns_to_one_state_draw_one_arrow_that_parks_if_either_parks():
    dot = to_dot([_graph(Converging)])
    arrows = [line for line in dot.splitlines() if "f0__start -> f0__finish" in line]
    assert arrows == [
        '    f0__start -> f0__finish [label="parked / checked", tooltip="note", '
        "style=dashed, color=darkorange];"
    ]


def test_dot_draws_done_as_an_edge_to_one_end_sink_per_flow():
    dot = to_dot([_graph(Sample)])
    assert "box3d" not in dot
    assert dot.count('label="END"') == 1
    assert "f0__retry -> f0____end" in dot
    assert "f0__finish -> f0____end" in dot
    assert "__end" not in to_dot([_graph(Endless)])


def test_dot_draws_a_handoff_as_a_coloured_bubble_and_never_an_edge():
    dot = to_dot([_graph(Parent), _graph(Orphan)])
    assert 'f0__start__0 [label="handoff → Orphan", shape=box, fillcolor=plum]' in dot
    assert "-> f1____start" not in dot
    assert "f1____end ->" not in dot
    assert "back to" not in dot
    assert "f1____start [" in dot and "f1____end [" in dot
    assert "fillcolor=lightgreen" in dot and "fillcolor=gold" in dot
    alone = to_dot([_graph(Parent)])
    assert 'label="handoff → Orphan"' in alone
    assert "f1____start" not in alone


def test_dot_ids_are_flow_prefixed_so_two_flows_may_share_a_state_name():
    dot = to_dot(registry_graphs(_sample_registry()))
    assert "f0__start" in dot
    assert "f1__start" in dot




def test_dry_run_reports_problems_and_never_opens_a_run_dir():
    from workhorse.pyflow import run as pyflow_run

    class Stranded(Workflow):
        def start(self) -> Transition:
            return Done(None)

        def stranded(self) -> Transition:
            return Done(None)

    registry = RegistryAt("acme")
    registry.at = Path("/nonexistent")
    registry.entry_point(Stranded)
    calls: list[str] = []
    original = pyflow_run.registry_graphs

    spy = patch.object(
        pyflow_run, "registry_graphs", lambda reg: (calls.append(reg.name), original(reg))[1]
    )
    with spy, tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        code = pyflow_run.run_pyflow(
            pyflow_run.RunInvocation(registry, runs_dir=runs, dry_run=True)
        )
        assert code == 1
        assert not runs.exists(), "a failed preflight must not open a run dir"
    assert calls == ["acme"]


def test_dry_run_drives_the_machine_without_running_a_node():
    from workhorse.pyflow import run as pyflow_run

    ran: list[str] = []

    kit = Blueprint("dry")

    @kit.node
    def touch(logger: Any) -> Report:
        ran.append("touch")
        return Report(verdict="real")

    class Quick(Workflow):
        def start(self) -> Transition:
            self.call(touch)
            return Done("finished")

    registry = RegistryAt("acme")
    registry.add_blueprints(kit)
    registry.entry_point(Quick)
    with tempfile.TemporaryDirectory() as tmp:
        registry.at = Path(tmp)
        code = pyflow_run.run_pyflow(
            pyflow_run.RunInvocation(
                registry, runs_dir=Path(tmp) / "runs", run_id="real", dry_run=True
            )
        )
    assert code == 0
    assert ran == [], "a dry run must not execute a node"


def test_a_dry_run_records_which_stand_in_answered_each_seam():
    """`events.jsonl` is the durable record, so it has to say more than "entered"."""
    from workhorse.pyflow import run as pyflow_run

    kit = Blueprint("marks")

    @kit.node(stub=lambda logger: Report(verdict="stand-in"))
    def declared_node(logger: Any) -> Report:
        return Report(verdict="real")

    @kit.node
    def bare_node(logger: Any) -> Report:
        return Report(verdict="real")

    class Marked(Workflow):
        def start(self) -> Transition:
            self.call(declared_node)
            self.call(bare_node)
            self.agent("prompts/review.md", returns=Report)
            self.agent("prompts/record.md", returns=Report)
            self.agent("prompts/sign.md", returns=Signed)
            return Done(None)

    registry = RegistryAt("acme")
    registry.add_blueprints(kit)
    registry.stub_agents({"review": {"verdict": "ok"}})
    registry.entry_point(Marked)
    with tempfile.TemporaryDirectory() as tmp:
        prompts = Path(tmp) / "prompts"
        prompts.mkdir()
        (prompts / "review.md").write_text("hi")
        (prompts / "record.md").write_text("hi")
        (prompts / "sign.md").write_text("hi")
        registry.at = Path(tmp)
        runs = Path(tmp) / "runs"
        code = pyflow_run.run_pyflow(
            pyflow_run.RunInvocation(registry, runs_dir=runs, dry_run=True)
        )
        lines = (runs / "acme-dry-run" / "events.jsonl").read_text().splitlines()

    assert code == 0
    events = [json.loads(line) for line in lines]
    entered = {
        e["node"]: e.get("stub")
        for e in events
        if e.get("phase") == "enter" and ("blueprint" in e or "prompt" in e)
    }
    assert entered == {
        "declared_node": "declared",
        "bare_node": "blank",
        "review": "declared",
        "record": "blank",
        "sign": "declared",
    }, entered


def test_dry_run_uses_its_own_run_dir_rather_than_a_real_runs_checkpoint():
    from workhorse.pyflow import run as pyflow_run

    class Quick(Workflow):
        def start(self) -> Transition:
            return Done(None)

    registry = RegistryAt("acme")
    registry.entry_point(Quick)
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp) / "runs"
        registry.at = Path(tmp)
        pyflow_run.run_pyflow(
            pyflow_run.RunInvocation(
                registry, runs_dir=runs, run_id="week-long", dry_run=True
            )
        )
        assert not (runs / "acme-week-long").exists()
        assert (runs / "acme-dry-run").is_dir()


class Halts(Workflow):
    """A machine that can terminate either way, and whose measurement never says `ok`."""

    def start(self) -> Transition:
        report = self.call(measure, "over")
        if report.verdict == "ok":
            return Done(report)
        raise WorkflowFailed("budget exhausted")


_HALTING: RegistryAt | None = None


def _halting_registry() -> RegistryAt:
    """One registry for `Halts`, for the same reason `_sample_registry` is a singleton."""
    global _HALTING
    if _HALTING is None:
        registry = RegistryAt("acme")
        registry.add_blueprints(bp)
        registry.entry_point(Halts)
        _HALTING = registry
    return _HALTING


def _run_halting(*, dry_run: bool) -> tuple[int, str]:
    from workhorse.pyflow import run as pyflow_run

    registry = _halting_registry()
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        registry.at = Path(tmp)
        with contextlib.redirect_stdout(out):
            code = pyflow_run.run_pyflow(
                pyflow_run.RunInvocation(
                    registry, runs_dir=Path(tmp) / "runs", run_id="halt", dry_run=dry_run
                )
            )
    return code, out.getvalue()


def test_dry_run_reports_a_fail_terminal_rather_than_failing_on_it():
    code, out = _run_halting(dry_run=True)
    assert code == 0, out
    assert "fail terminal in 'start'" in out, out
    assert "budget exhausted" in out, out
    assert "stand-in values" in out, out


def test_a_real_run_still_fails_on_the_same_fail_terminal():
    code, out = _run_halting(dry_run=False)
    assert code == 1, out
    assert "ERROR: budget exhausted" in out, out


class HaltsAfterASignedReply(Workflow):
    """A machine whose happy path its reply schema declared, and which fails anyway."""

    def start(self) -> Transition:
        reply = self.agent("prompts/sign.md", returns=Signed)
        if reply.verdict == "ok":
            return Done(reply)
        raise WorkflowFailed("budget exhausted")


def test_a_dry_run_whose_schema_declared_the_happy_path_fails_on_the_fail_terminal():
    """A declared reply says the path should succeed, so reaching the fail terminal is a finding."""
    from workhorse.pyflow import run as pyflow_run

    registry = RegistryAt("acme")
    registry.entry_point(HaltsAfterASignedReply)
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        prompts = Path(tmp) / "prompts"
        prompts.mkdir()
        (prompts / "sign.md").write_text("hi")
        registry.at = Path(tmp)
        with contextlib.redirect_stdout(out):
            code = pyflow_run.run_pyflow(
                pyflow_run.RunInvocation(
                    registry, runs_dir=Path(tmp) / "runs", run_id="halt", dry_run=True
                )
            )
    assert code == 1, out.getvalue()
    assert "ERROR: budget exhausted" in out.getvalue(), out.getvalue()


SUBJECTS_STARTED: list[str] = []


@dry_run(subject="stood in")
class NeedsASubject(Workflow):
    """A machine that cannot start without a launch parameter, and declares the one a dry run starts with."""

    subject: str

    def start(self) -> Transition:
        SUBJECTS_STARTED.append(self.subject)
        return Done(Report())


SEEDING = RegistryAt("acme")
SEEDING.entry_point(NeedsASubject)


def _launch_needing_a_subject(params: dict[str, str], *, dry_run: bool) -> int:
    from workhorse.pyflow import run as pyflow_run

    SUBJECTS_STARTED.clear()
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        SEEDING.at = Path(tmp)
        return pyflow_run.run_pyflow(
            pyflow_run.RunInvocation(SEEDING, runs_dir=Path(tmp) / "runs", run_id="seeded", params=params, dry_run=dry_run)
        )


def test_a_dry_run_starts_from_the_launch_parameters_the_workflow_declared():
    assert _launch_needing_a_subject({}, dry_run=True) == 0
    assert SUBJECTS_STARTED == ["stood in"]


def test_a_launch_parameter_named_on_the_dry_run_wins_over_the_declared_one():
    assert _launch_needing_a_subject({"subject": "named"}, dry_run=True) == 0
    assert SUBJECTS_STARTED == ["named"]


def test_a_real_run_never_starts_from_the_declared_launch_parameters():
    assert _launch_needing_a_subject({}, dry_run=False) != 0
    assert SUBJECTS_STARTED == []


def _run_naming_a_skill(
    tmp: Path, monkeypatch: pytest.MonkeyPatch, *, installed: bool, dry_run: bool
) -> tuple[int, str]:
    """Drive a trivial workflow whose one prompt names a skill, from a repo that has it or not."""
    from workhorse.pyflow import run as pyflow_run

    class Named(Workflow):
        def start(self) -> Transition:
            return Done(None)

    repo = tmp / "acme"
    (repo / ".git").mkdir(parents=True, exist_ok=True)
    if installed:
        skill = repo / ".claude/skills/acme-story-docs/SKILL.md"
        skill.parent.mkdir(parents=True, exist_ok=True)
        skill.write_text("---\nname: acme-story-docs\nmetadata:\n  name: story-docs\n---\n")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("HOME", str(tmp / "home"))
    monkeypatch.setenv("AGENT_CLI", "claude")

    registry = RegistryAt("acme")
    registry.entry_point(Named)
    workflow_dir = tmp / "wf"
    prompts = workflow_dir / "prompts"
    prompts.mkdir(parents=True, exist_ok=True)
    (prompts / "review.md").write_text('{{ skill_link("story-docs") }}\n', encoding="utf-8")
    registry.at = workflow_dir
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = pyflow_run.run_pyflow(
            pyflow_run.RunInvocation(
                registry, runs_dir=tmp / f"runs-{dry_run}", run_id="refs", dry_run=dry_run
            )
        )
    return code, out.getvalue()


def test_an_unresolvable_skill_reference_warns_a_real_run_and_fails_a_dry_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A named skill the harness will not load stops the turn that asks for it, so the run says so before it starts."""
    code, out = _run_naming_a_skill(tmp_path, monkeypatch, installed=False, dry_run=False)
    assert code == 0, out
    assert "WARNING" in out and "story-docs" in out, out

    code, out = _run_naming_a_skill(tmp_path, monkeypatch, installed=False, dry_run=True)
    assert code == 1, out
    assert "ERROR" in out and "story-docs" in out, out


def test_a_run_whose_skills_are_installed_is_not_warned_about_references(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, out = _run_naming_a_skill(tmp_path, monkeypatch, installed=True, dry_run=True)
    assert code == 0, out
    assert "story-docs" not in out, out


def test_the_run_parser_carries_dry_run():
    from workhorse.cli.parser import build_parser

    args = build_parser(prog="workhorse-acme", workflow="acme").parse_args(
        ["run", "--dry-run"]
    )
    assert args.dry_run is True




def _dot_args(**kwargs: Any) -> Any:
    """The `dot` Namespace argparse would have built."""
    import argparse

    defaults = {"name": None, "output": None, "registry": None, "flow": None}
    return argparse.Namespace(**{**defaults, **kwargs})


def test_dot_renders_a_python_workflow_from_its_registry():
    import io
    from contextlib import redirect_stdout

    from workhorse.cli.dot import run as run_dot

    buffer = io.StringIO()
    with redirect_stdout(buffer):
        run_dot(_dot_args(registry=_sample_registry()))
    assert buffer.getvalue().startswith("digraph acme {")


def test_dot_renders_only_the_flow_it_is_asked_for():
    import io
    from contextlib import redirect_stdout

    from workhorse.cli.dot import run as run_dot

    buffer = io.StringIO()
    with redirect_stdout(buffer):
        run_dot(_dot_args(registry=_sample_registry(), flow="orphan"))
    dot = buffer.getvalue()
    assert 'label="orphan"' in dot
    assert "review" not in dot
    with pytest.raises(SystemExit, match="no flow named 'acme-flow'.*Orphan, Sample, default, orphan"):
        run_dot(_dot_args(registry=_sample_registry(), flow="acme-flow"))


def test_dot_rejects_pin_and_leaf_at_the_parser():
    """`--pin`/`--leaf` collapsed a *declared* YAML branch."""
    from workhorse.cli.parser import build_parser

    for flag in ("--pin", "--leaf"):
        try:
            build_parser(prog="workhorse-acme", workflow="acme").parse_args(
                ["dot", flag, "mode=epic"]
            )
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError(f"{flag} should no longer parse")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"PASS  {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL  {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    raise SystemExit(1 if failed else 0)


@dry_run(verdict="ok")
class Checked(Report):
    pass


checking = Blueprint("checking")


@checking.node
def inspect(logger: Any) -> Checked:
    """A node whose real body would never say ok."""
    return Checked(verdict="broken")


class WalksPastItsOwnNode(Workflow):
    """A machine whose happy path hinges on a node's reply, not an agent's."""

    def start(self) -> Transition:
        found = self.call(inspect)
        if found.verdict == "ok":
            return Done("clean")
        raise WorkflowFailed("the node's stand-in did not honour the declared reply")


def test_a_node_stand_in_answers_with_the_reply_its_model_declared():
    from workhorse.pyflow import run as pyflow_run

    registry = RegistryAt("acme")
    registry.add_blueprints(checking)
    registry.entry_point(WalksPastItsOwnNode)
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        registry.at = Path(tmp)
        with contextlib.redirect_stdout(out):
            code = pyflow_run.run_pyflow(
                pyflow_run.RunInvocation(
                    registry, runs_dir=Path(tmp) / "runs", run_id="node", dry_run=True
                )
            )
    assert code == 0, out.getvalue()


class ParksOnAGate(Workflow):
    """A machine whose stand-ins lead straight to an operator gate."""

    def start(self) -> Transition:
        return Await("questions.md", "why?", self.finish)

    def finish(self) -> Transition:
        return Done(None)


def test_a_dry_run_that_reaches_a_gate_fails_instead_of_parking():
    from workhorse.pyflow import run as pyflow_run

    registry = RegistryAt("acme")
    registry.entry_point(ParksOnAGate)
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        registry.at = Path(tmp)
        with contextlib.redirect_stdout(out):
            code = pyflow_run.run_pyflow(
                pyflow_run.RunInvocation(
                    registry, runs_dir=Path(tmp) / "runs", run_id="gate", dry_run=True
                )
            )
    assert code == 1, out.getvalue()
    assert "dry-run reached a" in out.getvalue(), out.getvalue()
    assert "'start'" in out.getvalue(), out.getvalue()
