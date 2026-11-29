"""``groom recent``: the latest runs and how each one ended."""

from __future__ import annotations

import sys


def recent(
    limit: int = 10,
    workflow: str = "",
    alive_since_s: float | None = None,
    as_json: bool = False,
    ending: str = "",
) -> None:
    """Print the most recent runs the database has telemetry for, alive or dead, with how each ended."""
    import datetime as _dt
    import json as _json
    import time

    from groom import causes, history, projection, store
    from groom.models import RunTelemetry

    if ending and ending not in history.LABELS:
        print(f"unknown ending {ending!r}; choose one of {', '.join(history.LABELS)}", file=sys.stderr)
        raise SystemExit(2)

    cutoff = float(alive_since_s) if alive_since_s is not None else projection.LIVE_AFTER_S
    now = time.time()

    def is_alive(row: store.RecentRun) -> bool:
        tel = RunTelemetry(
            run_id=row.run_id,
            last_telemetry_ts=row.max_ts,
            terminal="ended" if row.ended else "",
        )
        return projection.is_live(tel, now, within=cutoff)

    def ended(row: store.RecentRun, alive: bool) -> tuple[str, str, str]:
        """The History ending name, the recorded cause and the printed text of one run."""
        if alive:
            return "", "", "-"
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
        return name, cause, text

    picked: list[tuple[store.RecentRun, bool, tuple[str, str, str]]] = []
    for row in store.recent_runs(limit=0 if ending else limit, workflow=workflow):
        if limit > 0 and len(picked) >= limit:
            break
        alive = is_alive(row)
        found = ended(row, alive)
        if not ending or found[0] == ending:
            picked.append((row, alive, found))
    rows = [row for row, _, _ in picked]

    if as_json:
        out = []
        for row, alive, (name, cause, _) in picked:
            out.append(
                {
                    "run": row.run_id,
                    "workflow": row.workflow,
                    "last_seen": row.max_ts,
                    "alive": alive,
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

    header = f"{'run':<34} {'workflow':<20} {'lifecycle':<10} {'last':<17} {'spans':>7} ending"
    lines = [header, "-" * len(header)]
    for row, alive, (_, _, text) in picked:
        last_ts = (
            _dt.datetime.fromtimestamp(row.max_ts).strftime("%Y-%m-%d %H:%M")
            if row.max_ts
            else "-"
        )
        marker = "alive" if alive else "dead "
        lines.append(
            f"{str(row.run_id)[:34]:<34} {str(row.workflow or '-')[:20]:<20}"
            f" {marker:<10} {last_ts:<17} {row.spans:>7} {text}"
        )
    print("\n".join(lines))
    print(f"\n{len(rows)} run(s); liveness threshold = {cutoff:g}s without telemetry.")
