"""Which `if` a diagram shows around each step of a state."""
from __future__ import annotations

import ast
import re
import textwrap

import pytest

from workhorse.pyflow import Continue, Done, Workflow
from workhorse.pyflow.dot import to_dot
from workhorse.pyflow.graph import state_graph
from workhorse.pyflow.guards import call_guards


def _sides(source: str) -> dict[str, list[str]]:
    guards = call_guards(ast.parse(textwrap.dedent(source)), returns_end=True)
    return {
        ast.unparse(call.func): [("" if guard.holds else "not ") + guard.condition for guard in held]
        for call, held in guards.items()
    }


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("if x:\n  a()\nelse:\n  b()\nc()", {"a": ["x"], "b": ["not x"], "c": []}),
        ("if x:\n  return a()\nb()", {"a": ["x"], "b": ["not x"]}),
        ("if x:\n  a()\nelse:\n  raise b()\nc()", {"a": ["x"], "b": ["not x"], "c": ["x"]}),
        ("if x():\n  if y:\n    a()\n  b()", {"x": [], "a": ["x()", "y"], "b": ["x()"]}),
        ("if x:\n  a()\nelif y:\n  b()\nelse:\n  c()", {"a": ["x"], "b": ["not x", "y"], "c": ["not x", "not y"]}),
        ("if (n := x()) and y:\n  a()", {"x": [], "a": ["n and y"]}),
        ("d = a() if x else b()", {"a": ["x"], "b": ["not x"]}),
        (
            "try:\n  a()\nexcept E:\n  return b()\nfinally:\n  c()\nd()",
            {"a": [], "b": ["E raised"], "c": [], "d": ["not E raised"]},
        ),
        (
            "match v:\n  case 1:\n    a()\n  case 2:\n    b()\n  case _:\n    c()\nd()",
            {"a": ["v is 1"], "b": ["not v is 1", "v is 2"], "c": ["not v is 1", "not v is 2"], "d": []},
        ),
        ("with a() as f:\n  for i in b():\n    if x:\n      c()", {"a": [], "b": [], "c": ["x"]}),
    ],
)
def test_each_call_sits_under_the_sides_that_reach_it(body: str, expected: dict[str, list[str]]) -> None:
    assert _sides("def f():\n" + textwrap.indent(body, "    ")) == expected


class Picks(Workflow):
    ready: bool = False
    known: bool = False

    def start(self) -> Continue | Done:
        if not self.ready:
            return Done(None).because("nothing to do")
        self._turn()
        self.agent("tell the owner", label="tell", returns=str)
        return Done(None).because("told")

    def _turn(self) -> str:
        if self.known:
            return self.agent("repair it", label="repair", returns=str)
        return self.agent("build it", label="build", returns=str)


def test_a_turn_under_an_if_is_drawn_on_its_own_side() -> None:
    text = to_dot([state_graph(Picks)])
    names = {step: name for step, name in re.findall(r'^ +(\w+) \[label="(?:AGENT )?(\w*)', text, re.M)}
    arrows = {
        (names.get(tail, ""), names.get(head, ""), label)
        for tail, head, label in re.findall(r'^ +(f0__start__\w+) -> (f0__start__\w+)(?: \[label="([^"]*)".*)?;', text, re.M)
    }
    assert arrows == {
        ("", "leaves", "[not self.ready]"),
        ("", "", "[else]"),
        ("", "repair", "[self.known]"),
        ("", "build", "[else]"),
        ("repair", "tell", ""),
        ("build", "tell", ""),
    }
