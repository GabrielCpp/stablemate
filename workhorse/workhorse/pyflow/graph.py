"""The state graph of a Python workflow, read off its own source."""
from __future__ import annotations

import ast
import inspect
import textwrap
from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path

from workhorse.pyflow.errors import WorkflowDefinitionError
from workhorse.pyflow.guards import Guard, call_guards
from workhorse.pyflow.prompts import dotted_name, prompt_literals, prompt_title, text_title
from workhorse.pyflow.registry import Registry
from workhorse.pyflow.turn_session import TurnSession, turn_session
from workhorse.pyflow.workflow import StateSpec, Workflow

_TARGET_ARG = {"Continue": 1, "Await": 2}


@dataclass(frozen=True)
class Edge:
    """One transition a state can return."""

    target: str
    kind: str = "continue"
    params: tuple[str, ...] = ()
    reason: str = ""
    dynamic: bool = False
    dangling: bool = False
    via: str = ""
    binds: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Step:
    """One thing a state's body runs: a node call, an agent turn, or a handoff."""

    kind: str
    name: str
    summary: str = ""
    dynamic: bool = False
    inline: bool = False
    text: str = ""
    session: TurnSession | None = None
    turns: tuple[Step, ...] = ()
    guards: tuple[Guard, ...] = ()

    @property
    def file(self) -> str:
        """The prompt's file name, or the node name — what a label shows."""
        return self.name.rsplit("/", 1)[-1]


@dataclass(frozen=True)
class StateNode:
    """One state, and what its body was seen to do."""

    name: str
    edges: tuple[Edge, ...] = ()
    steps: tuple[Step, ...] = ()
    opaque: bool = False

    @property
    def terminal(self) -> bool:
        """The body constructs `Done(...)` somewhere — the machine *can* end here."""
        return any(edge.kind == "done" for edge in self.edges)

    def holding(self, held: Mapping[str, tuple[Step, ...]]) -> StateNode:
        """This state with each handoff told the agent turns its sub-flow takes."""
        steps = (replace(s, turns=held.get(s.name, ())) if s.kind == "handoff" else s for s in self.steps)
        return replace(self, steps=tuple(steps))

    @property
    def handoffs(self) -> tuple[str, ...]:
        """Sub-workflows reached through `self.handoff(...)`."""
        return tuple(dict.fromkeys(s.name for s in self.steps if s.kind == "handoff"))

    @property
    def calls(self) -> tuple[str, ...]:
        """Blueprint nodes reached through `self.call(...)`, in source order."""
        return tuple(dict.fromkeys(step.name for step in self.steps if step.kind == "call"))

    @property
    def prompts(self) -> tuple[str, ...]:
        """Literal prompt paths passed to `self.agent(...)`, in source order."""
        turns = (s for s in self.steps if s.kind == "agent" and not s.dynamic and not s.inline)
        return tuple(dict.fromkeys(s.name for s in turns))


@dataclass(frozen=True)
class FlowGraph:
    """One `Workflow` subclass as a machine."""

    workflow: str
    names: tuple[str, ...] = ()
    start: str = ""
    states: tuple[StateNode, ...] = field(default=())

    @property
    def label(self) -> str:
        """What `dot` titles this flow: its flow names, else the class name."""
        return "/".join(self.names) or self.workflow

    @property
    def turns(self) -> tuple[Step, ...]:
        """Each agent turn this flow takes itself, once."""
        return tuple(dict.fromkeys(step for node in self.states for step in node.steps if step.kind == "agent"))

    def state(self, name: str) -> StateNode | None:
        for node in self.states:
            if node.name == name:
                return node
        return None

    def reachable(self) -> set[str]:
        """States reachable from `start` over statically readable edges."""
        seen: set[str] = set()
        queue = deque([self.start])
        while queue:
            name = queue.popleft()
            if name in seen:
                continue
            node = self.state(name)
            if node is None:
                continue
            seen.add(name)
            queue.extend(
                edge.target
                for edge in node.edges
                if edge.kind != "done" and not edge.dynamic and not edge.dangling
            )
        return seen

    def unreachable(self) -> tuple[str, ...]:
        reached = self.reachable()
        return tuple(node.name for node in self.states if node.name not in reached)

    def prompts(self) -> tuple[tuple[str, str], ...]:
        """(state, prompt path) for every literal `self.agent(...)` in the flow."""
        return tuple(
            (node.name, prompt) for node in self.states for prompt in node.prompts
        )


def state_graph(
    cls: type[Workflow], names: Iterable[str] = (), workflow_dir: Path | None = None
) -> FlowGraph:
    """Read `cls` into a `FlowGraph`."""
    specs = (cls.states.get(name) for name in sorted(cls.state_names()))
    states = _resolve_returns(
        tuple(_read_state(cls, spec, workflow_dir) for spec in specs if spec is not None)
    )
    return FlowGraph(
        workflow=cls.__name__,
        names=tuple(names),
        start=cls.start_state,
        states=states,
    )


def _resolve_returns(states: tuple[StateNode, ...]) -> tuple[StateNode, ...]:
    """Replace each return to the state a parameter names with an edge to every state a caller binds it to."""
    names = {node.name for node in states}
    resolved: list[StateNode] = []
    for node in states:
        edges: list[Edge] = []
        for edge in node.edges:
            values = dict.fromkeys(
                value
                for other in states
                for into in other.edges
                if edge.via and into.target == node.name and not into.dynamic
                for param, value in into.binds
                if param == edge.via
            )
            if not values:
                edges.append(edge)
                continue
            edges.extend(
                replace(edge, target=value, dynamic=False, via="", dangling=value not in names)
                for value in values
            )
        resolved.append(replace(node, edges=tuple(dict.fromkeys(edges))))
    return tuple(resolved)


def registry_graphs(registry: Registry) -> list[FlowGraph]:
    """One graph per distinct workflow class in `registry`, entry flow first."""
    by_class: dict[type[Workflow], list[str]] = {}
    if registry.entry is not None:
        by_class[registry.entry] = []
    for flow_name, cls in registry.flows.items():
        by_class.setdefault(cls, []).append(flow_name)
    try:
        directory: Path | None = registry.directory()
    except WorkflowDefinitionError:
        directory = None
    graphs = [state_graph(cls, names, directory) for cls, names in by_class.items()]
    held = {graph.workflow: graph.turns for graph in graphs}
    return [replace(graph, states=tuple(state.holding(held) for state in graph.states)) for graph in graphs]


@dataclass
class _Found:
    """What a scan has seen so far."""

    edges: list[Edge] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)
    consumed: set[ast.AST] = field(default_factory=set)


def _read_state(cls: type[Workflow], spec: StateSpec, workflow_dir: Path | None) -> StateNode:
    tree = _source_tree(spec.fn)
    if tree is None:
        return StateNode(name=spec.name, opaque=True)

    found = _Found()
    _scan(cls, tree, found, {spec.name}, _names(spec.fn), workflow_dir, owner=spec.name)
    gate = getattr(spec.fn, "churn_gate", "")
    if gate:
        found.edges.append(
            Edge(
                target=gate,
                kind="continue",
                dangling=gate not in cls.state_names(),
                reason="entered too many times",
                binds=(("state", spec.name),),
            )
        )
    return StateNode(
        name=spec.name,
        edges=tuple(dict.fromkeys(found.edges)),
        steps=tuple(dict.fromkeys(found.steps)),
    )


def _scan(
    cls: type[Workflow],
    tree: ast.AST,
    found: _Found,
    seen: set[str],
    names: Mapping[str, object],
    workflow_dir: Path | None = None,
    owner: str = "",
    bound: dict[str, str] | None = None,
    outer: tuple[Guard, ...] | None = None,
) -> None:
    """Record every seam this body reaches, following its private helpers and the functions it passes `self` to.

    `bound` holds the string literals the caller passed to the helper this body belongs to, and
    `outer` the sides of the `if`s that call sits under. A state's own body has neither.
    """
    bound = bound or {}
    guards = call_guards(tree, returns_end=outer is None)
    calls = (node for node in ast.walk(tree) if isinstance(node, ast.Call))
    for node in sorted(calls, key=lambda call: (call.lineno, call.col_offset)):
        if node in found.consumed:
            continue
        held = (outer or ()) + guards.get(node, ())
        step = partial(Step, guards=held)
        inner, reason = _unwrap_because(node)
        if inner is not None:
            found.consumed.add(inner)
            node = inner
        dotted = dotted_name(node.func)
        if dotted is None:
            continue
        tail = dotted.rsplit(".", 1)[-1]
        if tail == "Done":
            found.edges.append(Edge(target="", kind="done", reason=reason))
        elif tail in _TARGET_ARG:
            found.edges.append(_read_edge(cls, tail, node, reason, bound))
        elif dotted == "self.call":
            ident = _first_ident(node)
            if ident:
                found.steps.append(step("call", ident, _doc_summary(names, node.args[0])))
        elif dotted == "self.agent":
            label = _keyword_literal(node, "label")
            session = turn_session(cls, node, tree, names)
            if label is not None:
                body = _first_literal(node) or ""
                found.steps.append(
                    step("agent", label, text_title(body), inline=True, text=body, session=session)
                )
                continue
            prompts = prompt_literals(cls, node, tree)
            for prompt in prompts:
                found.steps.append(step("agent", prompt, prompt_title(prompt, workflow_dir), session=session))
            if not prompts and node.args:
                found.steps.append(
                    step("agent", "?", _unparse(node.args[0]), dynamic=True, session=session)
                )
        elif dotted == "self.pipeline":
            if owner:
                found.edges.append(
                    Edge(target=owner, kind="continue", reason="another chunk")
                )
            _scan_drain_target(cls, node, found)
        elif dotted == "self.handoff":
            child = _first_ident(node)
            if child:
                found.steps.append(step("handoff", child))
        else:
            fn, me = _helper(cls, node, dotted, names)
            helper = _source_tree(fn, me) if tail not in seen else None
            if helper is not None:
                passed = _literal_args(fn, node, 0 if dotted.startswith("self.") else 1, bound)
                _scan(cls, helper, found, seen | {tail}, _names(fn), workflow_dir, owner=owner, bound=passed, outer=held)


def _helper(
    cls: type[Workflow], call: ast.Call, dotted: str, names: Mapping[str, object]
) -> tuple[object, str]:
    """The function `call` hands the workflow to as its first argument, and the name that function gives it. None when there is no such function."""
    if dotted.startswith("self._"):
        return getattr(cls, dotted.removeprefix("self."), None), "self"
    fn = _resolve(names, dotted)
    if not (call.args and dotted_name(call.args[0]) == "self" and inspect.isfunction(fn)):
        return None, "self"
    return fn, next(iter(inspect.signature(fn).parameters), "self")


def _names(fn: object) -> Mapping[str, object]:
    """The module names the body of `fn` can use."""
    return getattr(inspect.unwrap(fn), "__globals__", {}) if callable(fn) else {}


def _resolve(names: Mapping[str, object], dotted: str) -> object:
    """What a dotted name stands for among `names`, else None."""
    head, *rest = dotted.split(".")
    target = names.get(head)
    for attr in rest:
        target = getattr(target, attr, None)
    return target


_PIPELINE_OWN = frozenset({"to", "n", "work", "laps", "strict"})


def _scan_drain_target(cls: type[Workflow], call: ast.Call, found: _Found) -> None:
    """Record where a `self.pipeline(..., to=...)` call sends its rows: an edge to a state, or a handoff step for a flow."""
    to = next((kw.value for kw in call.keywords if kw.arg == "to"), None)
    if to is None:
        return
    if isinstance(to, ast.Attribute) and dotted_name(to.value) == "self":
        extra = tuple(kw.arg for kw in call.keywords if kw.arg and kw.arg not in _PIPELINE_OWN)
        found.edges.append(
            Edge(
                target=to.attr,
                kind="continue",
                params=("items", *extra),
                reason="drain target",
                dangling=to.attr not in cls.state_names(),
            )
        )
        return
    dotted = dotted_name(to)
    if dotted:
        found.steps.append(Step("handoff", dotted.rsplit(".", 1)[-1]))


def _unwrap_because(call: ast.Call) -> tuple[ast.Call | None, str]:
    """`(inner transition call, reason)` when `call` is `<transition>.because(...)`."""
    func = call.func
    if not (isinstance(func, ast.Attribute) and func.attr == "because"):
        return None, ""
    inner = func.value
    if not isinstance(inner, ast.Call):
        return None, ""
    dotted = dotted_name(inner.func)
    if dotted is None or dotted.rsplit(".", 1)[-1] not in ("Continue", "Await", "Done"):
        return None, ""
    return inner, _first_literal(call) or ""


def _read_edge(
    cls: type[Workflow], ctor: str, call: ast.Call, reason: str, bound: dict[str, str]
) -> Edge:
    index = _TARGET_ARG[ctor]
    kind = "await" if ctor == "Await" else "continue"
    expr = call.args[index] if len(call.args) > index else None

    named = _getattr_name(expr)
    target = expr.attr if isinstance(expr, ast.Attribute) and dotted_name(expr.value) == "self" else None
    if named is not None:
        target = _literal(named, bound)
    if target is not None:
        spec = cls.states.get(target)
        return Edge(
            target=target,
            kind=kind,
            params=_param_names(cls, target, call, index),
            reason=reason,
            dangling=target not in cls.state_names(),
            binds=tuple(_literal_args(spec.fn if spec else None, call, index + 1, bound).items()),
        )
    via = named.id if isinstance(named, ast.Name) else ""
    return Edge(target=_unparse(expr), kind=kind, reason=reason, dynamic=True, via=via)


def _getattr_name(expr: ast.expr | None) -> ast.expr | None:
    """The name argument of `getattr(self, name)`, else None."""
    if not (isinstance(expr, ast.Call) and dotted_name(expr.func) == "getattr" and len(expr.args) == 2):
        return None
    return expr.args[1] if dotted_name(expr.args[0]) == "self" else None


def _literal(expr: ast.expr, bound: dict[str, str]) -> str | None:
    """The string `expr` stands for: a string constant, or a name the caller bound to one."""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return expr.value
    return bound.get(expr.id) if isinstance(expr, ast.Name) else None


def _literal_args(fn: object, call: ast.Call, skip: int, bound: dict[str, str]) -> dict[str, str]:
    """The parameters of `fn` that `call` passes a string literal, positional ones after `skip` named by the signature."""
    try:
        names = list(inspect.signature(fn).parameters)[1:] if callable(fn) else []
    except (TypeError, ValueError):
        names = []
    pairs = list(zip(names, call.args[skip:], strict=False))
    pairs += [(kw.arg, kw.value) for kw in call.keywords if kw.arg]
    return {name: value for name, expr in pairs if (value := _literal(expr, bound)) is not None}


def _param_names(
    cls: type[Workflow], target: str, call: ast.Call, index: int
) -> tuple[str, ...]:
    """The parameter names this transition binds, positional ones resolved by name."""
    keywords = [kw.arg for kw in call.keywords if kw.arg]
    extra = max(len(call.args) - index - 1, 0)
    positional: list[str] = []
    spec = cls.states.get(target)
    if spec is not None and extra:
        try:
            names = list(inspect.signature(spec.fn).parameters)[1:]
        except (TypeError, ValueError):
            names = []
        positional = names[:extra]
    return tuple(positional + keywords)


def _source_tree(fn: object, me: str = "self") -> ast.AST | None:
    """Parse a function's own source with the workflow it takes as `me` read as `self`, or None when it cannot be read."""
    if not callable(fn):
        return None
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
    except (OSError, TypeError, SyntaxError):
        return None
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == me:
            node.id = "self"
    return tree


def _first_ident(call: ast.Call) -> str | None:
    """The name of the first positional argument — a node or workflow reference."""
    if not call.args:
        return None
    dotted = dotted_name(call.args[0])
    return dotted.rsplit(".", 1)[-1] if dotted else None


def _first_literal(call: ast.Call) -> str | None:
    """The first positional argument when it is a string constant."""
    return _literal(call.args[0], {}) if call.args else None


def _keyword_literal(call: ast.Call, name: str) -> str | None:
    """The string constant passed as keyword `name`, or `None` when it is absent or not a constant."""
    return next((_literal(kw.value, {}) for kw in call.keywords if kw.arg == name), None)


def _unparse(expr: ast.expr | None) -> str:
    if expr is None:
        return "?"
    try:
        return ast.unparse(expr)
    except Exception:  # noqa: BLE001 — a label is never worth failing a render over
        return "?"


def _doc_summary(names: Mapping[str, object], ref: ast.expr) -> str:
    """The first line of the docstring of the node `ref` names, else empty."""
    target = _resolve(names, dotted_name(ref) or "")
    doc = (inspect.getdoc(target) or "").strip() if target is not None else ""
    return doc.splitlines()[0].strip() if doc else ""


__all__ = [
    "Edge",
    "FlowGraph",
    "StateNode",
    "Step",
    "registry_graphs",
    "state_graph",
]
