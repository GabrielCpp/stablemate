"""What the run's agent CLI is and can do, read by the engine from its environment and by a workflow through the engine."""
from __future__ import annotations

from typing import TYPE_CHECKING

from workhorse.profile import resolve_delegates_for

if TYPE_CHECKING:
    from workhorse.pyflow.engine import Engine, RunEnv


class EngineAgentCli:
    """The engine's answers about its agent CLI. A dry run answers from the fields of `RunEnv`."""

    env: RunEnv

    @property
    def subagents(self) -> bool:
        """Whether this run's agent CLI can spawn subagents. A dry run answers from `RunEnv.subagents`, which is `False` unless a test sets it."""
        if self.env.dry_run:
            return self.env.subagents
        runner = self.env.agent_runner
        return runner is not None and runner.backend.supports_subagents

    @property
    def cli(self) -> str:
        """The name of this run's agent CLI. A dry run answers from `RunEnv.cli`, which is empty unless a test sets it."""
        if self.env.dry_run:
            return self.env.cli
        runner = self.env.agent_runner
        return runner.backend.name if runner is not None else ""

    def has_delegate(self, role: str) -> bool:
        """Whether this run's agent CLI is launched with a subagent named `role`. A dry run answers from `RunEnv.subagents`."""
        if self.env.dry_run:
            return self.env.subagents
        runner = self.env.agent_runner
        if runner is None or not runner.backend.supports_subagents:
            return False
        return role in {
            d.name for d in resolve_delegates_for(runner.backend.name, runner.profile.name)
        }


class WorkflowAgentCli:
    """A workflow's view of the engine's answers about its agent CLI."""

    def _require_engine(self) -> Engine:
        raise NotImplementedError

    @property
    def subagents(self) -> bool:
        """Whether the agent CLI running this workflow can spawn subagents. A dry run answers `False` unless the test environment sets it."""
        return self._require_engine().subagents

    @property
    def cli(self) -> str:
        """The name of the agent CLI running this workflow. A dry run answers an empty name unless the test environment sets `cli`."""
        return self._require_engine().cli

    def has_delegate(self, role: str) -> bool:
        """Whether the agent CLI is launched with a subagent named `role`. A dry run answers `False` unless the test environment sets `subagents`."""
        return self._require_engine().has_delegate(role)
