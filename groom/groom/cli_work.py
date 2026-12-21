"""`groom work`: what one story, epic or other unit of work cost across every run that served it."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Any

from groom import run_stops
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


def _when(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=UTC).strftime("%Y-%m-%d %H:%M")


def _stopped(stops: run_stops.RunStops | None) -> str:
    if stops is None:
        return "    stops: run folder not on this machine"
    causes = ", ".join(f"{cause} {count}" for cause, count in sorted(stops.stops.items())) or "none"
    return f"    stops: {causes}; rewinds {stops.rewinds}"


def _format(found: work.WorkSpend, stops: dict[str, run_stops.RunStops | None]) -> str:
    header = f"  {'':<44} {'turns':>6} {'cost $':>10} {'hours':>8}"
    lines = [
        f"{found.unit.kind}={found.unit.value}",
        f"outcome: {found.outcome or 'status unknown'}; ${found.unfinished_cost_usd:.2f} spent in runs that did not end in success",
        header,
        _line("total", found.total),
    ]
    for title, split in (("by repository", found.by_repository), ("by workflow", found.by_workflow)):
        lines.append(title)
        lines.extend(_line(name or "(unknown)", spend) for name, spend in split.items())
    lines.append("runs, in the order they took it up")
    for visit in found.runs:
        lines.append(_line(PurePosixPath(visit.run_dir).name or visit.run_id, visit.spend))
        lines.append(
            f"    {_when(visit.first_ts)} to {_when(visit.last_ts)}, {visit.processes} processes,"
            f" ended {visit.ending or 'not yet'}; waited {visit.cap_wait_s / 3600:.1f} h on usage limits,"
            f" {visit.operator_wait_s / 3600:.1f} h on the operator"
        )
        lines.append(_stopped(stops[visit.run_dir]))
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
    stops = {visit.run_dir: run_stops.read(visit.run_dir, visit.processes) for visit in found.runs}
    if args.as_json:
        answer = found.to_dict()
        for visit in answer["runs"]:
            read = stops[visit["run_dir"]]
            visit["stops"] = read.to_dict() if read is not None else None
        print(json.dumps(answer, indent=2))
        return
    print(_format(found, stops))
