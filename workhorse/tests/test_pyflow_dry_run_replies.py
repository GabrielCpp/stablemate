"""A dry run answers a node with the reply its model declared, and fails at an operator gate."""

from __future__ import annotations

from typing import Any

from _registry_runs import RegistryAt, run_in_temp
from pydantic import BaseModel

from workhorse.pyflow import Await, Blueprint, Done, Workflow, WorkflowFailed, dry_run


Transition = Any


@dry_run(verdict="ok")
class Checked(BaseModel):
    verdict: str = ""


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
    registry = RegistryAt("acme")
    registry.add_blueprints(checking)
    registry.entry_point(WalksPastItsOwnNode)
    code, out = run_in_temp(registry, "node", dry_run=True)
    assert code == 0, out


class ParksOnAGate(Workflow):
    """A machine whose stand-ins lead straight to an operator gate."""

    def start(self) -> Transition:
        return Await("questions.md", "why?", self.finish)

    def finish(self) -> Transition:
        return Done(None)


def test_a_dry_run_that_reaches_a_gate_fails_instead_of_parking():
    registry = RegistryAt("acme")
    registry.entry_point(ParksOnAGate)
    code, out = run_in_temp(registry, "gate", dry_run=True)
    assert code == 1, out
    assert "dry-run reached a" in out, out
    assert "'start'" in out, out
