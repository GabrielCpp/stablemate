"""Render Python state machines to Graphviz DOT."""
from __future__ import annotations

import re
import textwrap
from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import takewhile

from workhorse.pyflow.graph import Edge, FlowGraph, StateNode, Step
from workhorse.pyflow.turn_session import Use

_HEADER = (
    "  rankdir=TB;\n"
    "  bgcolor=white;\n"
    "  compound=true;\n"
    "  newrank=true;\n"
    '  node [shape=box, style="rounded,filled", fillcolor=lightblue];\n'
    "  edge [color=darkblue, fontsize=10];\n"
)

_LOOK = {
    "continue": "",
    "await": "style=dashed, color=darkorange",
    "done": "color=darkgoldenrod",
}

_STEP_STYLE = {
    "call": "shape=box, fillcolor=white",
    "agent": "shape=note",
    "handoff": "shape=box, fillcolor=plum",
}

_SESSION_FILL: dict[Use, str] = {
    "new": "lightyellow",
    "opens": "palegreen",
    "continues": "orange",
    "either": "palegreen:orange",
}
_SESSION_LEGEND: list[tuple[Use, str]] = [
    ("new", "a fresh session for this turn alone"),
    ("opens", "creates the session NAME and keeps it"),
    ("continues", "reuses the session NAME, with all it read"),
    ("either", "creates NAME, then reuses it when the turn comes back"),
]

_WAY_OUT = 'label="leaves", shape=plaintext, style="", fontsize=9'

_LEGEND = [
    "  subgraph cluster_legend {",
    '    label="legend";',
    "    style=dashed; color=gray50; fontsize=11;",
    '    node [shape=plaintext, style="", fillcolor=white, fontsize=10];',
    '    legend_a [label=""]; legend_b [label=""];',
    '    legend_c [label=""]; legend_d [label=""];',
    '    legend_e [label=""]; legend_f [label=""];',
    '    legend_a -> legend_b [label="continue"];',
    '    legend_c -> legend_d [label="await: parked on an operator gate", '
    "style=dashed, color=darkorange];",
    '    legend_e -> legend_f [label="done: the flow ends", color=darkgoldenrod];',
    '    subgraph cluster_legend_state {',
    '      label="a state: what it runs, along its arrows";',
    '      style="rounded,filled"; fillcolor=lightblue; color=steelblue;',
    '      node [style="filled"];',
    f'      legend_call [label="a node call\\nits docstring;\\ndrawn once, at its first use", {_STEP_STYLE["call"]}];',
    *(
        f'      legend_agent_{use} [label="AGENT prompt.md\\n{meaning}", '
        f'{_STEP_STYLE["agent"]}, fillcolor="{_SESSION_FILL[use]}"];'
        for use, meaning in _SESSION_LEGEND
    ),
    f'      legend_handoff [label="SUB-WORKFLOW with its own diagram\\nrun to its END, then back here;\\nlists the agent turns inside it", '
    f'{_STEP_STYLE["handoff"]}];',
    f"      legend_call -> {' -> '.join(f'legend_agent_{use}' for use, _ in _SESSION_LEGEND)} -> legend_handoff [style=invis];",
    '      legend_if [label="", shape=diamond, fillcolor=white, width=0.3, height=0.3];',
    '      legend_then [label="one side of an if", shape=plaintext, style=""]; legend_else [label="the other side", shape=plaintext, style=""];',
    '      legend_if -> legend_then [label="[condition]", fontsize=9]; legend_if -> legend_else [label="[else]", fontsize=9];',
    '      legend_name [label="One session name is one conversation,\\nin every state and every diagram that shows it.", shape=plaintext, style=""];',
    "      legend_handoff -> legend_name [style=invis]; legend_name -> legend_if [style=invis];",
    "    }",
    "  }",
]


_Bubbles = list[tuple[str, Step]]
_Tails = list[tuple[str, str]]


def to_dot(graphs: Sequence[FlowGraph], name: str | None = None) -> str:
    """Render `graphs` to a Graphviz DOT document."""
    lines: list[str] = [f"digraph {_sanitize(name or 'workflow')} {{", _HEADER.rstrip("\n"), ""]
    labels = {graph.workflow: graph.label for graph in graphs}
    for index, whole in enumerate(graphs):
        graph = replace(whole, states=tuple(replace(node, steps=_once(node.steps)) for node in whole.states))
        if index:
            lines.append("")
        _emit_flow(graph, lines, prefix=f"f{index}__", labels=labels)
    lines.append("")
    lines.extend(_LEGEND)
    lines.append("}")
    return "\n".join(lines) + "\n"


def _once(steps: Sequence[Step]) -> tuple[Step, ...]:
    """The steps with a node call the state repeats kept at its first place. Every agent turn and handoff stays."""
    kept: dict[tuple[object, ...], Step] = {}
    for step in steps:
        kept.setdefault((step.name,) if step.kind == "call" else (step.name, step.guards), step)
    return tuple(kept.values())


def _emit_flow(
    graph: FlowGraph, lines: list[str], *, prefix: str, labels: dict[str, str]
) -> None:
    cluster = _sanitize(f"cluster_{graph.label}_{prefix}")
    lines.append(f"  subgraph {cluster} {{")
    lines.append(f'    label="{_esc(graph.label)}";')
    lines.append("    style=dashed; color=gray50; fontsize=11;")
    lines.append("")

    start_id = f"{prefix}__start"
    end_id = f"{prefix}__end"
    unreachable = set(graph.unreachable())
    lines.append(f'    {start_id} [label="START", shape=circle, fillcolor=lightgreen, width=0.4];')

    for node in graph.states:
        _emit_state(node, lines, prefix=prefix, unreachable=unreachable, labels=labels)
    if any(node.terminal for node in graph.states):
        lines.append(f'    {end_id} [label="END", shape=doublecircle, fillcolor=gold, width=0.4];')
    lines.append("")

    first = graph.state(graph.start)
    entry = _entry(prefix, first) if first is not None else _id(prefix, graph.start)
    clip = _clip(prefix, None, first).lstrip(", ")
    lines.append(f"    {start_id} -> {entry}{f' [{clip}]' if clip else ''};")
    for node in graph.states:
        for edges in _merged(node.edges):
            lines.append(f"    {_edge(prefix, node, edges, graph)};")
    lines.append("  }")


def _cluster(prefix: str, node: StateNode) -> str:
    return _sanitize(f"cluster_{prefix}{node.name}")


def _entry(prefix: str, node: StateNode) -> str:
    """The DOT node an edge into this state points at: its first bubble or choice, else itself."""
    if not node.steps:
        return _id(prefix, node.name)
    return f"{_id(prefix, node.name)}__{'if0' if node.steps[0].guards else '0'}"


def _exit(prefix: str, node: StateNode) -> str:
    """The DOT node an edge out of this state leaves from: its last bubble, else itself."""
    count = len(node.steps)
    return f"{_id(prefix, node.name)}__{count - 1}" if count else _id(prefix, node.name)


def _clip(prefix: str, tail: StateNode | None, head: StateNode | None) -> str:
    """`ltail`/`lhead` attributes so an edge stops at a boxed state's border."""
    attrs = []
    if tail is not None and tail.steps:
        attrs.append(f"ltail={_cluster(prefix, tail)}")
    if head is not None and head.steps:
        attrs.append(f"lhead={_cluster(prefix, head)}")
    return "".join(f", {a}" for a in attrs)


def _emit_state(
    node: StateNode,
    lines: list[str],
    *,
    prefix: str,
    unreachable: set[str],
    labels: dict[str, str],
) -> None:
    """A state: a rounded box holding one bubble per step, or a plain box when it runs nothing."""
    defect = node.opaque or node.name in unreachable
    fill = "lightcoral" if defect else "lightblue"
    steps = node.steps
    if not steps:
        attrs = [f'label="{_esc(node.name)}"']
        if defect:
            attrs.append(f"fillcolor={fill}")
        if node.opaque:
            attrs.append('style="rounded,filled,dashed"')
        lines.append(f"    {_id(prefix, node.name)} [{', '.join(attrs)}];")
        return
    lines.append(f"    subgraph {_cluster(prefix, node)} {{")
    lines.append(f'      label="{_esc(node.name)}"; fontsize=12;')
    lines.append(f'      style="rounded,filled"; fillcolor={fill}; color=steelblue;')
    lines.append('      node [style="filled", fontsize=10];')
    ids = [f"{_id(prefix, node.name)}__{i}" for i in range(len(steps))]
    for step_id, step in zip(ids, steps, strict=True):
        if step.kind == "handoff":
            parts = [f"SUB-WORKFLOW {labels.get(step.name, step.name)}", *(_turn_line(turn) for turn in step.turns)]
        elif step.kind == "agent":
            parts = [f"AGENT {step.file}", step.summary, step.session.caption if step.session else ""]
        else:
            parts = [step.file, step.summary]
        label = _wrapped([part for part in parts if part])
        lines.append(f'      {step_id} [label="{label}", {_step_style(step)}];')
    choices = _Choices(f"{_id(prefix, node.name)}__", lines)
    choices.leave(choices.follow(list(zip(ids, steps, strict=True)), 0, []))
    lines.append("    }")


@dataclass
class _Choices:
    """Draws the order a state's bubbles run in, with a diamond where an `if` picks between them."""

    prefix: str
    lines: list[str]
    drawn: int = 0
    left: int = 0

    def follow(self, steps: _Bubbles, depth: int, tails: _Tails) -> _Tails:
        """Join `steps` one after the other onto `tails`, and answer what the next bubble joins onto."""
        while steps:
            step_id, step = steps[0]
            if len(step.guards) <= depth:
                self._join(tails, step_id)
                tails, steps = [(step_id, "")], steps[1:]
                continue
            at = step.guards[depth].at
            held = list(takewhile(lambda one: len(one[1].guards) > depth and one[1].guards[depth].at == at, steps))
            tails, steps = self._choice(held, depth, tails), steps[len(held) :]
        return tails

    def _choice(self, steps: _Bubbles, depth: int, tails: _Tails) -> _Tails:
        """One diamond, with the bubbles of each side of its `if` under the condition that picks them."""
        guard = steps[0][1].guards[depth]
        diamond = f"{self.prefix}if{self.drawn}"
        self.drawn += 1
        self.lines.append(f'      {diamond} [label="", shape=diamond, fillcolor=white, width=0.3, height=0.3];')
        self._join(tails, diamond)
        after: _Tails = []
        for holds, text, ends in (
            (True, f"[{guard.condition}]", guard.ends_if_true),
            (False, "[else]", guard.ends_if_false),
        ):
            side = [one for one in steps if one[1].guards[depth].holds is holds]
            left = self.follow(side, depth + 1, [(diamond, text)])
            if ends:
                self.leave(left)
            after += [] if ends else left
        return after

    def leave(self, tails: _Tails) -> None:
        """Mark each side of an `if` that runs nothing more and leaves the state."""
        for tail, text in tails:
            if text:
                mark = f"{self.prefix}out{self.left}"
                self.left += 1
                self.lines.append(f"      {mark} [{_WAY_OUT}];")
                self._join([(tail, text)], mark)

    def _join(self, tails: _Tails, head: str) -> None:
        for tail, text in tails:
            label = f' [label="{_wrapped([text])}", fontsize=9]' if text else ""
            self.lines.append(f"      {tail} -> {head}{label};")


def _step_style(step: Step) -> str:
    """The look of a bubble. An agent turn is filled by what it does to its session."""
    fill = f', fillcolor="{_SESSION_FILL[step.session.use]}"' if step.session else ""
    return f"{_STEP_STYLE[step.kind]}{fill}"


def _turn_line(turn: Step) -> str:
    """An agent turn as one line of the sub-flow that takes it."""
    return f"AGENT {turn.file}: {turn.session.caption}" if turn.session else f"AGENT {turn.file}"


def _merged(edges: Sequence[Edge]) -> list[list[Edge]]:
    """The state's edges grouped by where they lead, so two returns to one place draw one arrow."""
    groups: dict[tuple[str, str], list[Edge]] = {}
    for edge in edges:
        key = ("done", "") if edge.kind == "done" else ("dynamic" if edge.dynamic else "state", edge.target)
        groups.setdefault(key, []).append(edge)
    return list(groups.values())


def _edge(prefix: str, node: StateNode, edges: Sequence[Edge], graph: FlowGraph) -> str:
    """One arrow for every transition from `node` to the same place."""
    edge = edges[0]
    into: StateNode | None = None
    if edge.kind == "done":
        target = f"{prefix}__end"
        head = ""
    elif edge.dynamic:
        target = f"{_id(prefix, node.name)}__dyn"
        head = f'{target} [label="{_esc(edge.target)}", shape=note, fillcolor=lightgray]; '
    elif edge.dangling:
        target = _id(prefix, edge.target)
        head = f'{target} [label="{_esc(edge.target)}?", fillcolor=lightcoral]; '
    else:
        into = graph.state(edge.target)
        target = _entry(prefix, into) if into is not None else _id(prefix, edge.target)
        head = ""

    attrs = []
    reasons = list(dict.fromkeys(e.reason for e in edges if e.reason))
    if reasons:
        attrs.append(f'label="{_wrapped([" / ".join(reasons)])}"')
    params = list(dict.fromkeys(p for e in edges for p in e.params))
    if params:
        attrs.append(f'tooltip="{_esc(", ".join(params))}"')
    kind = "await" if any(e.kind == "await" for e in edges) else edge.kind
    if _LOOK[kind]:
        attrs.append(_LOOK[kind])
    clip = "" if into is node else _clip(prefix, node, into).lstrip(", ")
    if clip:
        attrs.append(clip)
    suffix = f" [{', '.join(attrs)}]" if attrs else ""
    return f"{head}{_exit(prefix, node)} -> {target}{suffix}"


_WRAP = 36


def _wrapped(parts: Sequence[str]) -> str:
    """A DOT label holding each part on lines no wider than `_WRAP`, so a long caption grows a box down, not across."""
    lines = [line for part in parts for line in textwrap.wrap(part, _WRAP) or [""]]
    return "\\n".join(_esc(line) for line in lines)


def _id(prefix: str, name: str) -> str:
    return _sanitize(f"{prefix}{name}")


def _esc(text: str) -> str:
    """Escape a string for use inside a DOT double-quoted label."""
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _sanitize(name: str) -> str:
    """A valid DOT identifier derived from an arbitrary flow or state name."""
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", name)
    return cleaned or "workflow"


__all__ = ["to_dot"]
