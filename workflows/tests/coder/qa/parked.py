"""The Resolve stand-in the QA flow's tests park runs with."""
from __future__ import annotations

from collections.abc import Callable
import json
from pathlib import Path
from typing import Any

from workhorse.pyflow import Done, Workflow

from workhorse_workflows.coder.work_item import Work


class _Parked(Exception):
    """Raised by the Resolve stand-in to stop a run right at its question."""


class _Resolve:
    """A `Resolve` that records each question it is asked and answers one canned text, or stops the run."""

    def __init__(self) -> None:
        self.answer = "Use the staging bucket."
        self.park = False
        self.on_ask: Callable[[], None] | None = None
        self.asked: list[Work] = []
        self.modes: list[str] = []
        outer = self

        class Resolve(Workflow):
            ask: Any = None
            operator_mode: str = ""

            def start(self) -> Done:
                outer.asked.append(self.ask)
                outer.modes.append(self.operator_mode)
                if outer.on_ask is not None:
                    outer.on_ask()
                if outer.park:
                    raise _Parked
                return Done(outer.answer)

        self.flow = Resolve


def write_proof(spec: Path) -> None:
    if (spec / "qa-evidence.json").is_file():
        return
    traces = spec / "qa" / "traces"
    traces.mkdir(parents=True, exist_ok=True)
    (traces / "call.http.json").write_text("{}\n", encoding="utf-8")
    (spec / "qa" / "qa-run.ndjson").write_text(
        "\n".join([
            json.dumps({"kind": "scenario_start", "scenario": "services.api:Play", "target": "call"}),
            json.dumps({"kind": "http-trace", "scenario": "services.api:Play", "path": "qa/traces/call.http.json"}),
        ]) + "\n",
        encoding="utf-8",
    )
    (spec / "qa-evidence.json").write_text(
        json.dumps({"overall": "Pass", "criteria": [{"id": "services.api:Play"}]}),
        encoding="utf-8",
    )
