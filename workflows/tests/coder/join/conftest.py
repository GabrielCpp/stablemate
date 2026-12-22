"""The settle world, and the stack and the plays of a joined branch scripted over it."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import pytest
from coder.settle.conftest import World, github, world
from workhorse.pyflow.engine import RunEnv
from workhorse.pyflow.blueprint import NODE_ATTR, node_spec
from workhorse_workflows.coder.join import join as join_flow, move
from workhorse_workflows.coder.join.join import Join
from workhorse_workflows.coder.join.value import Joined
from workhorse_workflows.coder.qa.value import BasePlay, CoveredServices, StackStatus, StackTarget, StackTornDown

__all__ = ["github", "world"]

BRANCH = "milestone/MS-0001"


class Plays:
    """The books, the stack and one scripted reading per play, the last one repeated."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.services = ["acme.api"]
        self.ready: Literal["yes", "no"] = "yes"
        self.readings: list[BasePlay] = [BasePlay(played=True)]
        self.played: list[dict[str, Any]] = []
        self.released = 0

        def covered_services(logger: Any) -> CoveredServices:
            return CoveredServices(services=self.services)

        def stack_target(logger: Any, story: str = "", lease: str = "", services: list[str] | None = None) -> StackTarget:
            return StackTarget(near="api", lease=lease)

        def ensure_stack(logger: Any, near: str = "", lease: str = "", services: list[str] | None = None) -> StackStatus:
            return StackStatus(ready=self.ready, failed_step="serve")

        def release_copy(logger: Any, near: str = "", lease: str = "", services: list[str] | None = None) -> StackTornDown:
            self.released += 1
            return StackTornDown(torn_down="yes")

        def play_base(logger: Any, services: list[str], copy: str, spec_dir: str, **kwargs: Any) -> BasePlay:
            self.played.append({"services": services, "files": sorted(path.name for path in Path(spec_dir).iterdir()), **kwargs})
            return self.readings.pop(0) if len(self.readings) > 1 else self.readings[0]

        for fn in (covered_services, stack_target, ensure_stack, release_copy):
            setattr(fn, NODE_ATTR, replace(node_spec(getattr(join_flow, fn.__name__)), fn=fn))
            monkeypatch.setattr(join_flow, fn.__name__, fn)
        monkeypatch.setattr(move, "play_base", play_base)


@pytest.fixture
def plays(monkeypatch: pytest.MonkeyPatch) -> Plays:
    return Plays(monkeypatch)


@pytest.fixture
def join(world: World, plays: Plays, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]) -> Callable[..., Joined]:
    """One join of the branch in a run folder of its own."""

    def _join(agent: Any = None, *, name: str = "join", mode: Literal["auto", "human", "operator"] = "operator") -> Joined:
        return drive_flow(Join(branch=BRANCH, operator_mode=mode), env(name=name), agent)

    return _join
