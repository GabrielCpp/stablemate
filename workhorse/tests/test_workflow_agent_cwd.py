"""An agent turn works in the repository its flow was given, never in the process's own directory."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from workhorse.artifacts import ArtifactWriter
from workhorse.config_run import RunConfig
from workhorse.pyflow import Done, Workflow
from workhorse.pyflow.driver import drive
from workhorse.pyflow.engine import RunEnv


class Reply(BaseModel):
    kind: str = "?"


class Asks(Workflow):
    cwd: str | None = None

    def start(self) -> Any:
        if self.cwd:
            return Done(self.agent("Say hello.", label="greet", returns=Reply, cwd=self.cwd).kind)
        return Done(self.agent("Say hello.", label="greet", returns=Reply).kind)


def _cwds(tmp: str, flow: Workflow) -> list[str]:
    writer = ArtifactWriter("acme", Path(tmp) / "runs", run_id="t")
    seen: list[str] = []
    record = writer.record_node

    def spy(node_id: str, phase: Any, **fields: Any) -> None:
        if phase == "enter" and node_id == "greet":
            seen.append(fields["repository_cwd"])
        record(node_id, phase, **fields)

    setattr(writer, "record_node", spy)
    env = RunEnv(
        writer=writer,
        workflow_dir=Path(tmp),
        session_id_path=writer.run_dir / ".session_id",
        config=RunConfig(),
        dry_run=True,
    )
    drive(flow, env)
    return seen


def test_an_agent_turn_runs_in_the_flow_repo_dir() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        assert _cwds(tmp, Asks(repo_dir=str(Path(tmp) / "story"))) == [str(Path(tmp) / "story")]


def test_an_agent_turn_keeps_the_cwd_its_caller_names() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        assert _cwds(tmp, Asks(repo_dir=str(Path(tmp) / "story"), cwd=str(Path(tmp) / "other"))) == [str(Path(tmp) / "other")]


def test_an_agent_turn_of_a_flow_with_no_repo_dir_names_no_cwd() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        assert _cwds(tmp, Asks()) == [""]
