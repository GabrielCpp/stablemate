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


class ScriptedAgent:
    """A scripted agent backend: each prompt id has a list of replies, the last one repeating."""

    def __init__(self, script: dict[str, list[dict[str, Any]]]) -> None:
        self.script = {stem: list(replies) for stem, replies in script.items()}
        self.calls: list[str] = []
        self.args: list[dict[str, Any]] = []

    def react(self, node: Any, reply: dict[str, Any]) -> None:
        return None

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        self.calls.append(node.id)
        self.args.append(ctx.as_dict())
        replies = self.script.get(node.id)
        if not replies:
            raise AssertionError(f"no scripted reply for {node.id!r} (calls: {self.calls})")
        reply = replies.pop(0) if len(replies) > 1 else replies[0]
        self.react(node, reply)
        return f"(scripted) {node.prompt}", reply
