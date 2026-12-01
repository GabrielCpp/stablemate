"""Test doubles for the ports a workflow drive is handed."""

from __future__ import annotations

from collections import Counter
from typing import Any

from workhorse.runner.backends.null import NullBackend
from workhorse.runner.ladder import AgentRunner


class CallLog:
    """A scripted agent's record of the turns it served, by prompt stem."""

    calls: list[str]
    args: list[dict[str, Any]]

    def counts(self) -> Counter[str]:
        return Counter(self.calls)

    def args_for(self, stem: str) -> list[dict[str, Any]]:
        return [a for s, a in zip(self.calls, self.args, strict=True) if s == stem]


class StubRunner(AgentRunner):
    """An ``AgentRunner`` whose one operation is a plain function the test supplies."""

    def __init__(self, agent: Any, backend: Any = None) -> None:
        super().__init__(backend=backend or NullBackend())
        self._agent = agent

    def run(self, *args: Any, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        return self._agent(*args, **kwargs)
