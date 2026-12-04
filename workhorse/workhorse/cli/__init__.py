"""The command line a *workflow* binds — the only one workhorse ships."""
from __future__ import annotations

import sys
from typing import Protocol

from workhorse._vendor.stablemate_core.config import ConfigError
from workhorse.cli import run as run_cmd
from workhorse.cli.parser import COMMANDS_BY_NAME, build_parser
from workhorse.pyflow.registry import Registry


class ConsoleEntry(Protocol):
    """What a `[project.scripts]` target is: a callable that also carries a name."""

    __name__: str
    registry: Registry

    def __call__(self, argv: list[str] | None = None) -> None: ...

_SUBCOMMANDS = frozenset(COMMANDS_BY_NAME)
_DEFAULT_COMMAND = "run"


def main(
    argv: list[str] | None,
    *,
    workflow: str,
    registry: Registry,
) -> None:
    """One workflow's whole command line."""
    argv = list(sys.argv[1:] if argv is None else argv)

    if argv and argv[0] in ("-h", "--help"):
        pass
    elif not argv or argv[0] not in _SUBCOMMANDS:
        argv = [_DEFAULT_COMMAND] + list(argv)

    flow_cls = None
    if argv and argv[0] == _DEFAULT_COMMAND:
        flow_name = run_cmd.selected_flow_name(argv[1:], registry)
        flow_cls = registry.flows.get(flow_name) if flow_name else registry.entry

    parser = build_parser(
        prog=f"workhorse-{workflow}",
        workflow=workflow,
        registry=registry,
        flow_cls=flow_cls,
    )

    args = parser.parse_args(argv)
    args.registry = registry
    args.workflow = workflow

    try:
        COMMANDS_BY_NAME[args.command or _DEFAULT_COMMAND].run(args)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


def console_script(workflow: Registry) -> ConsoleEntry:
    """Build the callable a workflow's console script points at."""
    if not isinstance(workflow, Registry):
        raise TypeError(
            "console_script() takes the workflow's own Registry — the object "
            "`workflow.entry_point(SomeWorkflow)` returns — not "
            f"{type(workflow).__name__}. A name is no longer enough: workhorse resolves "
            "no workflow by name, so the script must carry the registry it runs."
        )
    return _Console(workflow)


class _Console:
    """A console script's callable, carrying the registry it runs."""

    def __init__(self, registry: Registry) -> None:
        self.registry = registry
        self.__name__ = f"workhorse_{registry.name.replace('-', '_')}"
        self.__qualname__ = self.__name__
        self.__doc__ = f"Console-script entry point for the '{registry.name}' workflow."

    def __call__(self, argv: list[str] | None = None) -> None:
        main(argv, workflow=self.registry.name, registry=self.registry)


__all__ = ["build_parser", "console_script", "main"]
