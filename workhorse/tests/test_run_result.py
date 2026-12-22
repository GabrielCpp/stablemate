"""A finished run keeps the result its last state returned."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from workhorse.artifacts import ArtifactWriter
from workhorse.config_run import RunConfig
from workhorse.pyflow import Done, Workflow
from workhorse.pyflow.driver import drive
from workhorse.pyflow.engine import RunEnv


class Verdict(BaseModel):
    status: str
    defects: list[str]


class Judged(Workflow):
    def start(self) -> Done:
        return Done(Verdict(status="refix", defects=["the list shows a stranger's claim"]))


def test_a_finished_run_keeps_its_result_beside_its_record(tmp_path: Path) -> None:
    writer = ArtifactWriter("judged", tmp_path / "runs", run_id="t")
    env = RunEnv(
        writer=writer,
        workflow_dir=tmp_path,
        session_id_path=writer.run_dir / ".session_id",
        config=RunConfig(),
    )

    drive(Judged(), env)

    assert json.loads((writer.run_dir / "run.json").read_text())["terminal"] == "terminal"
    assert json.loads((writer.run_dir / "context.json").read_text()) == {
        "result": {"status": "refix", "defects": ["the list shows a stranger's claim"]}
    }
