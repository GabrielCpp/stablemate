"""A workflow reads the name of the agent CLI running it."""
from __future__ import annotations

import tempfile
from typing import cast

from workhorse.pyflow import Done, Transition, Workflow
from workhorse.pyflow.driver import drive
from workhorse.runner.ladder import AgentRunner

from test_inline_prompt import _env


def _asks_cli() -> Workflow:
    class Asks(Workflow):
        def start(self) -> Transition:
            return Done(self.cli)

    return Asks()


def test_a_dry_run_environment_names_its_cli():
    with tempfile.TemporaryDirectory() as tmp:
        env = _env(tmp)
        env.dry_run = True
        env.cli = "claude"
        assert drive(_asks_cli(), env) == "claude"


def test_a_dry_run_names_no_cli_unless_the_environment_sets_one():
    with tempfile.TemporaryDirectory() as tmp:
        env = _env(tmp)
        env.dry_run = True
        assert drive(_asks_cli(), env) == ""


def test_a_live_run_reads_its_cli_from_its_backend():
    class Backend:
        name = "codex"

    class Runner:
        backend = Backend()

    with tempfile.TemporaryDirectory() as tmp:
        env = _env(tmp)
        env.agent_runner = cast(AgentRunner, Runner())
        assert drive(_asks_cli(), env) == "codex"
