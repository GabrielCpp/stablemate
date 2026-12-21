"""`groom work`: what one story, epic or other unit of work cost across every run that served it."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import PurePosixPath
from typing import Any

from groom.store import work


def register_subparser(subparsers: argparse._SubParsersAction[Any]) -> None:
    """Attach `groom work` to the root CLI parser."""
    parser = subparsers.add_parser(
        "work",
        help="Spend of one unit of work (story=ID, epic=ID, service=NAME, ...) summed over every run, repository and workflow that served it.",
    )
    parser.add_argument("unit", nargs="?", default=None, type=work.Unit.parse, help="KIND=ID, a label a workflow declared on its turns.")
    parser.add_argument(
        "--backfill",
        action="append",
        default=[],
        type=work.Unit.parse,
        metavar="KIND=ATTRIBUTE",
        help="File turns recorded before workflows declared labels: read ATTRIBUTE on the turn and the spans above it as KIND. Repeatable.",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Machine-readable.")


def _line(name: str, spend: work.Spend) -> str:
    return f"  {name:<44} {spend.turns:>6} {spend.cost_usd:>10.2f} {spend.agent_hours:>8.1f}"


def _format(found: work.WorkSpend) -> str:
    header = f"  {'':<44} {'turns':>6} {'cost $':>10} {'hours':>8}"
    lines = [f"{found.unit.kind}={found.unit.value}", header, _line("total", found.total)]
    by_run = {PurePosixPath(run).name: spend for run, spend in found.by_run.items()}
    for title, split in (
        ("by repository", found.by_repository),
        ("by workflow", found.by_workflow),
        ("by run", by_run),
    ):
        lines.append(title)
        lines.extend(_line(name or "(unknown)", spend) for name, spend in split.items())
    return "\n".join(lines)


def run(args: argparse.Namespace) -> None:
    """Fill the ledger, then answer for the unit the operator named."""
    names = {unit.kind: unit.value for unit in args.backfill}
    filed = work.catch_up()
    if names:
        filed += work.backfill(names)
        print(f"filed {filed} turns", file=sys.stderr)
    if not args.unit:
        return
    found = work.work_spend(args.unit)
    if found.total.turns == 0:
        print(f"no turn is filed under {args.unit.kind}={args.unit.value}", file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps(found.to_dict(), indent=2) if args.as_json else _format(found))
