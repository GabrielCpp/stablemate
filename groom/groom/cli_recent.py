"""``groom recent``: the latest runs and how each one ended."""

from __future__ import annotations

import argparse
import sys
from typing import Any


def recent(
    limit: int = 10,
    workflow: str = "",
    as_json: bool = False,
    ending: str = "",
) -> None:
    """Print the most recent runs the database has telemetry for, alive or dead, with how each ended."""
    import datetime as _dt
    import json as _json
    import time

    from groom import causes, history, projection, store
    from groom.status import Records, RunStatus, label_of, run_status

    if ending and ending not in history.LABELS:
        print(f"unknown ending {ending!r}; choose one of {', '.join(history.LABELS)}", file=sys.stderr)
        raise SystemExit(2)

    now = time.time()
    endings = {"success": "terminal", "gave-up": "terminal", "failed": "fail", "crashed": "aborted", "interrupted": "interrupted"}

    def judged(row: store.RecentRun) -> tuple[RunStatus, str, str, str]:
        """The run's status, its History ending name, the recorded cause and the printed ending text."""
        silent = Records(started_ts=row.max_ts, last_beat_ts=row.beat_ts)
        if not row.ended and run_status(silent, now) is RunStatus.ALIVE:
            return RunStatus.ALIVE, "", "", "-"
        summary = history.summarize(row.run_id, now) or {}
        name = str(summary.get("ending") or "none")
        cause = str(summary.get("cause") or "")
        label = history.LABELS[name]
        if name == "none":
            text = f"no ending, silent {projection.fmt_duration(now - row.max_ts)}"
        elif name == "crashed" and summary.get("error_class"):
            text = f"{label}: {summary['error_class']}"
        else:
            text = causes.label(label, cause)
        records = Records(
            started_ts=row.max_ts, last_beat_ts=row.beat_ts, ending=endings.get(name, ""), ended_ts=row.ended_ts
        )
        return run_status(records, now), name, cause, text

    picked: list[tuple[store.RecentRun, RunStatus, tuple[str, str, str]]] = []
    for row in store.recent_runs(limit=0 if ending else limit, workflow=workflow):
        if limit > 0 and len(picked) >= limit:
            break
        found = judged(row)
        if not ending or found[1] == ending:
            picked.append((row, found[0], found[1:]))
    rows = [row for row, _, _ in picked]

    if as_json:
        out = []
        for row, found_status, (name, cause, _) in picked:
            out.append(
                {
                    "run": row.run_id,
                    "workflow": row.workflow,
                    "last_seen": row.max_ts,
                    "status": found_status.value,
                    "spans": row.spans,
                    "ending": name,
                    "cause": cause,
                }
            )
        print(_json.dumps(out, indent=2))
        return

    if not rows:
        print(
            f"no runs found in {store.db_path()}."
            + (f" (workflow filter: {workflow!r})" if workflow else "")
        )
        return

    header = f"{'run':<34} {'workflow':<20} {'status':<12} {'last':<17} {'spans':>7} ending"
    lines = [header, "-" * len(header)]
    for row, found_status, (_, _, text) in picked:
        last_ts = (
            _dt.datetime.fromtimestamp(row.max_ts).strftime("%Y-%m-%d %H:%M")
            if row.max_ts
            else "-"
        )
        marker = label_of(found_status)
        lines.append(
            f"{str(row.run_id)[:34]:<34} {str(row.workflow or '-')[:20]:<20}"
            f" {marker:<12} {last_ts:<17} {row.spans:>7} {text}"
        )
    print("\n".join(lines))
    print(f"\n{len(rows)} run(s).")


def register_subparser(subparsers: argparse._SubParsersAction[Any]) -> None:
    """Attach `groom recent` to the root CLI parser."""
    recent_parser = subparsers.add_parser(
        "recent",
        help="List runs ordered by most-recent telemetry, each with its status and how it ended.",
    )
    recent_parser.add_argument(
        "-n",
        "--limit",
        type=int,
        default=10,
        dest="limit",
        help="How many runs to show (default 10; 0 = every run).",
    )
    recent_parser.add_argument(
        "--workflow",
        default="",
        help="Limit to one workflow name.",
    )
    recent_parser.add_argument(
        "--ending",
        default="",
        help="Limit to runs that ended this way: success, gave-up, failed, interrupted, crashed or none.",
    )
    recent_parser.add_argument(
        "--json", action="store_true", dest="as_json", help="Machine-readable output."
    )
