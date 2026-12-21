"""The scripted agent and the helpers the `review` flow's end-to-end tests share."""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from _fakes import CallLog
from workhorse.runner.backends.null import NullBackend
from workhorse.runner.failure import BackendInvocationError, TurnDeadlineExceeded

READ = "review-read"
VERIFY = "review-verify"

Reply = dict[str, Any] | Exception


class NamedBackend(NullBackend):
    """A backend that only gives the run a CLI name."""

    def __init__(self, name: str) -> None:
        self.name = name


def failure() -> Exception:
    """A turn that ends with nothing."""
    return BackendInvocationError("the CLI exited with status 1")


def cut() -> Exception:
    """A turn stopped at its deadline."""
    return TurnDeadlineExceeded("review", 60.0, 61.0)


def candidate(
    target: str = "api/main.go:3",
    issue: str = "the loop never ends",
    category: str = "Bug",
) -> dict[str, Any]:
    """One candidate the way a reader reports it."""
    return {"target": target, "issue": issue, "repair": "bound the loop", "category": category}


def read(*candidates: dict[str, Any]) -> dict[str, Any]:
    """A reading that found these candidates."""
    return {"status": "read", "candidates": list(candidates)}


def unavailable() -> dict[str, Any]:
    """The reply of a skill reviewer whose skill is not loaded."""
    return {"status": "unavailable"}


def confirmed(
    number: int,
    target: str = "api/main.go:3",
    category: str = "Bug",
    weight: str = "blocking",
) -> dict[str, Any]:
    """A verdict that keeps candidate `number`."""
    return {
        "number": number,
        "outcome": "confirmed",
        "evidence": "api/main.go:3 loops on a constant",
        "target": target,
        "issue": "the loop never ends",
        "repair": "bound the loop",
        "category": category,
        "weight": weight,
    }


def dropped(number: int) -> dict[str, Any]:
    """A verdict that drops candidate `number`."""
    return {"number": number, "outcome": "dropped", "evidence": "the caller bounds it"}


def verified(*verdicts: dict[str, Any], marks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """A verification reply carrying these verdicts and the marks of the answered defects."""
    return {"status": "verified", "verdicts": list(verdicts), "marks": marks or []}


def mark(item: str, outcome: str = "closed") -> dict[str, Any]:
    """The mark the verification gives one answered defect."""
    return {"id": item, "outcome": outcome, "evidence": "api/main.go:3 was read"}


class ScriptedAgent(CallLog):
    """Each review prompt answers from its own queue, in order. An exception in a queue is raised as the turn."""

    def __init__(self, script: dict[str, list[Reply]], on_turn: Callable[[str], None] | None = None) -> None:
        self.script = {stem: list(replies) for stem, replies in script.items()}
        self.on_turn = on_turn
        self.calls: list[str] = []
        self.args: list[dict[str, Any]] = []
        self.nodes: list[Any] = []

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        stem = Path(node.prompt).stem
        self.calls.append(stem)
        self.args.append(ctx.as_dict())
        self.nodes.append(node)
        if self.on_turn is not None:
            self.on_turn(stem)
        queue = self.script.get(stem)
        assert queue, f"the flow ran an unscripted turn: {stem}"
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return f"(scripted) {node.prompt}", reply


def run_file(run_dir: Path, name: str) -> Path:
    """A file the run left under its directory."""
    return run_dir / name


def report_json(run_dir: Path) -> dict[str, Any]:
    """The report as the run recorded it."""
    return json.loads((run_dir / "review.json").read_text(encoding="utf-8"))
