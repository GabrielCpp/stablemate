"""The command table, and the one parser built from it."""
from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass

from workhorse.cli import catalog, control, dot, environment, inbox, replay, run, version
from workhorse.pyflow.registry import Registry
from workhorse.pyflow.workflow import Workflow


@dataclass(frozen=True, slots=True)
class Command:
    """One subcommand: its name, its help line, its arguments, and what it does."""

    name: str
    help: str
    add_arguments: Callable[[argparse.ArgumentParser], None]
    run: Callable[[argparse.Namespace], None]


COMMANDS: tuple[Command, ...] = (
    Command(run.NAME, run.HELP, run.add_arguments, run.run),
    Command(dot.NAME, dot.HELP, dot.add_arguments, dot.run),
    Command(control.NAME, control.HELP, control.add_arguments, control.run),
    Command(inbox.NAME, inbox.HELP, inbox.add_arguments, inbox.run),
    Command(replay.NAME, replay.HELP, replay.add_arguments, replay.run),
    Command(environment.NAME, environment.HELP, environment.add_arguments, environment.run),
    Command(catalog.NAME, catalog.HELP, catalog.add_arguments, catalog.run),
    Command(version.NAME, version.HELP, version.add_arguments, version.run),
)

COMMANDS_BY_NAME: dict[str, Command] = {command.name: command for command in COMMANDS}


def build_parser(
    prog: str,
    workflow: str,
    *,
    registry: Registry | None = None,
    flow_cls: type[Workflow] | None = None,
) -> argparse.ArgumentParser:
    """The parser for one workflow's console script."""
    parser = argparse.ArgumentParser(
        prog=prog,
        description=f"Run the '{workflow}' workflow — a fail-soft agent workflow "
        "written as a Python state machine.",
        allow_abbrev=False,
    )
    sub = parser.add_subparsers(dest="command")
    for command in COMMANDS:
        subparser = sub.add_parser(command.name, help=command.help, allow_abbrev=False)
        if command.name == run.NAME:
            run.add_arguments(subparser, registry=registry, flow_cls=flow_cls)
        else:
            command.add_arguments(subparser)
    return parser
