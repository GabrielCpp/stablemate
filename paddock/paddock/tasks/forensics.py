"""Run-dir forensics: what the machinery did, read back off what a round staged."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any




PAUSE_RE = re.compile(r"\[([a-zA-Z0-9_.-]+)\]\s*⏸[^\n]*pausing\s*~?(\d+)\s*s")

WATCHED = ("qa-story", "document-story")

DRIVING_NODE = "run_qa_plan"
MAIN_FLOW = "main"
STORY_NODE = "open"
BUILD_NODES = ("build", "fix")
QUESTION_NODE = "operator"
WAIT_NODE = "park"




def events_of(path: Path) -> list[dict[str, Any]]:
    """Every readable event of one events file, in order."""
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("node"):
            out.append(event)
    return out


def entered_nodes(path: Path) -> list[str]:
    """The node ids one events file entered, in order."""
    return [str(event["node"]) for event in events_of(path) if event.get("phase") == "enter"]


def read_runs(runs_root: Path) -> list[dict[str, Any]]:
    """One row per recorded run: nodes entered, repairs of a built story, questions asked, waits for a person and why it stopped."""
    rows: list[dict[str, Any]] = []
    for directory in sorted(p for p in runs_root.glob("*") if p.is_dir()):
        path = directory / "events.jsonl"
        if not path.is_file():
            continue
        events = events_of(path)
        entered = [str(e["node"]) for e in events if e.get("phase") == "enter"]
        repairs = 0
        built = False
        for event in events:
            if event["node"] == STORY_NODE:
                built = False
            elif event["node"] in BUILD_NODES and event.get("phase") == "done":
                repairs += built
                built = True
        last = events[-1] if events else {}
        inside = [node for flow in directory.glob("**/events.jsonl") for node in entered_nodes(flow)]
        rows.append({
            "run": directory.name, "nodes": len(entered), "repairs": repairs,
            "questions": inside.count(QUESTION_NODE), "waits": inside.count(WAIT_NODE),
            "failed": any(node.endswith("_failed") for node in entered),
            "stopped": str(last.get("error") or "no reason given") if last.get("phase") == "interrupted" else "",
        })
    return rows


def cycles(entered: list[str], max_period: int = 4, min_repeats: int = 3) -> list[dict[str, Any]]:
    """Node cycles that repeat back-to-back in one entry sequence — the churn signal."""
    found: dict[tuple[str, ...], int] = {}
    i, n = 0, len(entered)
    while i < n:
        best: tuple[int, int] | None = None
        for p in range(1, max_period + 1):
            window = entered[i:i + p]
            if len(window) < p:
                break
            reps = 1
            while entered[i + reps * p: i + (reps + 1) * p] == window:
                reps += 1
            if reps >= min_repeats and (best is None or reps * p > best[0] * best[1]):
                best = (p, reps)
        if best is None:
            i += 1
            continue
        p, reps = best
        key = tuple(entered[i:i + p])
        found[key] = max(found.get(key, 0), reps)
        i += p * reps
    return [{"cycle": list(k), "repeats": v}
            for k, v in sorted(found.items(), key=lambda kv: -kv[1])]


def churn_candidates(runs_root: Path) -> list[dict[str, Any]]:
    """Every repeating cycle across every events file, flows included."""
    out: list[dict[str, Any]] = []
    root = runs_root
    for path in sorted(root.glob("**/events.jsonl")):
        where = path.parent.relative_to(root)
        for cycle in cycles(entered_nodes(path)):
            out.append({"where": str(where), **cycle})
    return sorted(out, key=lambda r: -int(r["repeats"]))


def _when(event: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(str(event["ts"]).replace("Z", "+00:00"))


def stop_of(run_dir: Path) -> datetime | None:
    """When the run at *run_dir* was stopped, or None when it was not."""
    path = run_dir / "events.jsonl"
    events = events_of(path) if path.is_file() else []
    stopped = bool(events) and events[-1].get("phase") == "interrupted"
    return _when(events[-1]) if stopped else None


def node_totals(artifacts: Path) -> tuple[dict[str, float], dict[str, int], dict[str, float]]:
    """(total_s, runs, longest_s) per node, summed across every events.jsonl.

    The node at work when its run was stopped is counted up to the stop.
    """
    total: dict[str, float] = defaultdict(float)
    runs: dict[str, int] = defaultdict(int)
    longest: dict[str, float] = defaultdict(float)
    for path in artifacts.glob("**/events.jsonl"):
        events = [event for event in events_of(path) if event.get("ts")]
        stop = stop_of(artifacts / path.relative_to(artifacts).parts[0])
        if stop is not None and events and events[-1].get("phase") == "enter":
            events.append({"ts": stop.isoformat(), "phase": "done", "node": events[-1]["node"]})
        open_at: dict[str, datetime] = {}
        for event in events:
            node = str(event["node"])
            if event.get("phase") == "enter":
                open_at[node] = _when(event)
            elif event.get("phase") in ("done", "interrupted") and node in open_at:
                spent = (_when(event) - open_at.pop(node)).total_seconds()
                total[node] += spent
                runs[node] += 1
                longest[node] = max(longest[node], spent)
    return total, runs, longest


def flow_containers(artifacts: Path) -> set[str]:
    """Nodes that are flows, not leaf work."""
    return {p.parent.parent.name for p in artifacts.glob("**/_flow/events.jsonl")}


def cap_wait_by_node(logs: Path) -> dict[str, float]:
    """Seconds each node spent sleeping on a usage cap, summed from the staged logs."""
    cap: dict[str, float] = defaultdict(float)
    for path in logs.glob("**/*.log"):
        text = path.read_text(encoding="utf-8", errors="replace")
        for node, secs in PAUSE_RE.findall(text):
            cap[node] += float(secs)
    return cap


def hang_candidates(
    runs_root: Path, artifacts: Path, threshold_s: float = 1800.0
) -> list[dict[str, Any]]:
    """Leaf nodes ranked by ACTIVE time per run, cap-wait subtracted."""
    total, runs, longest = node_totals(runs_root)
    cap = cap_wait_by_node(artifacts)
    containers = flow_containers(runs_root)
    out: list[dict[str, Any]] = []
    for node, spent in total.items():
        if node in containers:
            continue
        waited = min(cap.get(node, 0.0), spent)
        active = max(0.0, spent - waited)
        per_run = active / runs[node] if runs[node] else 0.0
        out.append({"node": node, "active_per_run": per_run, "cap_wait": waited,
                    "longest": longest[node], "runs": runs[node],
                    "hang": per_run >= threshold_s})
    return sorted(out, key=lambda r: -float(r["active_per_run"]))




def timing_of(run_id: str, wall_s: float, since_ts: float = 0.0) -> dict[str, Any]:
    """Per-trial wall clock, the run's own time partition, and per-node seconds."""
    from groom import store

    profile = store.run_profile(run_id) or {}
    nodes: dict[str, float] = {}
    for span in store.query_spans(run=run_id, limit=100000, since_ts=since_ts or None):
        if span.get("name") != span.get("node") or not span.get("node"):
            continue
        seconds = float(span.get("end_ts") or 0.0) - float(span.get("start_ts") or 0.0)
        if seconds > 0:
            nodes[str(span["node"])] = nodes.get(str(span["node"]), 0.0) + seconds
    return {
        "wall_s": round(wall_s, 1),
        "time_s": {
            key: round(value, 1)
            for key, value in (profile.get("time_s") or {}).items()
            if isinstance(value, (int, float))
        },
        "nodes_s": {node: round(seconds, 1) for node, seconds in sorted(nodes.items())},
        "driving_s": round(nodes.get(DRIVING_NODE, 0.0), 1),
    }


def laps_of(run_id: str, since_ts: float = 0.0) -> list[dict[str, Any]]:
    """This trial's per-node lap rows, persisted so the round can be re-scored later."""
    from groom import store

    keep = ("node", "work_items", "turns", "max_laps", "cost_usd", "est_cost_usd")
    return [
        {key: row.get(key) for key in keep}
        for row in store.loop_convergence(
            run=run_id, min_work_items=1, since_ts=since_ts or None
        )
    ]


def _is_compaction(line: str) -> bool:
    return '"compact_boundary"' in line and json.loads(line).get("subtype") == "compact_boundary"


def compactions_by_node(run_dir: Path) -> dict[str, int]:
    """How often each node's turns compacted, charging a resumed session's growth to the turn that grew it."""
    seen: dict[str, int] = {}
    found: dict[str, int] = defaultdict(int)
    for path in sorted((run_dir / "transcripts").glob("*__*.jsonl")):
        stem, _, session = path.name.removesuffix(".jsonl").partition("__")
        if session.endswith(".acp"):
            continue
        count = sum(_is_compaction(line) for line in path.read_text(encoding="utf-8").splitlines())
        found[stem.split("-", 2)[-1]] += max(0, count - seen.get(session, 0))
        seen[session] = max(count, seen.get(session, 0))
    return dict(found)


def _quota_records(run_dir: Path) -> list[tuple[str, dict[str, Any]]]:
    found: list[tuple[str, dict[str, Any]]] = []
    for path in sorted((run_dir / "transcripts").glob("*__*.jsonl")):
        if path.name.removesuffix(".jsonl").partition("__")[2].endswith(".acp"):
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if '"token_count"' not in line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            payload = record.get("payload") if isinstance(record, dict) else None
            if (
                record.get("type") == "event_msg"
                and isinstance(payload, dict)
                and payload.get("type") == "token_count"
                and isinstance(payload.get("rate_limits"), dict)
            ):
                found.append((str(record.get("timestamp") or ""), payload["rate_limits"]))
    return sorted(found, key=lambda item: item[0])


def quota_share(run_dir: Path) -> dict[str, Any] | None:
    """The plan quota a round spent, read off the codex rate-limit snapshots in its transcripts."""
    records = _quota_records(run_dir)
    if not records:
        return None
    windows: dict[str, dict[str, Any]] = {}
    for name in ("primary", "secondary"):
        segments: list[list[Any]] = []
        minutes_of: Any = None
        for _stamp, limits in records:
            window = limits.get(name)
            if not isinstance(window, dict) or not isinstance(window.get("used_percent"), (int, float)):
                continue
            minutes_of = window.get("window_minutes", minutes_of)
            used = float(window["used_percent"])
            reset = window.get("resets_at")
            if segments and _same_window(segments[-1][0], reset, minutes_of):
                segments[-1][2] = used
            else:
                segments.append([reset, used, used])
        if segments:
            windows[name] = {
                "window_minutes": minutes_of,
                "start_pct": segments[0][1],
                "end_pct": segments[-1][2],
                "used_pct": sum(max(0.0, last - first) for _reset, first, last in segments),
                "resets_crossed": len(segments) - 1,
            }
    plan = next((limits.get("plan_type") for _stamp, limits in reversed(records) if limits.get("plan_type")), None)
    return {"plan_type": plan, "windows": windows}


def _same_window(known: Any, reset: Any, minutes: Any) -> bool:
    """True unless the reset time jumped by half a window or more, since codex reports it to the second with jitter."""
    if not isinstance(known, (int, float)) or not isinstance(reset, (int, float)):
        return known == reset
    span = float(minutes) * 60.0 if isinstance(minutes, (int, float)) and minutes > 0 else 0.0
    return abs(float(reset) - float(known)) < span / 2 if span else known == reset


def quota_line(share: dict[str, Any] | None) -> str:
    """`quota: plus week +6.0%  5h +31.0% (1 reset)`, or a line saying the transcripts hold no plan usage."""
    if share is None:
        return "quota: no plan usage in the transcripts"
    names = {10080: "week", 300: "5h"}
    parts = []
    for window in sorted(share["windows"].values(), key=lambda w: -(w["window_minutes"] or 0)):
        label = names.get(window["window_minutes"], f"{window['window_minutes']}m")
        crossed = window["resets_crossed"]
        reset = f" ({crossed} reset{'s' if crossed != 1 else ''})" if crossed else ""
        parts.append(f"{label} +{window['used_pct']:.1f}%{reset}")
    return f"quota: {share['plan_type']} " + "  ".join(parts)


def flow_rows(turns: list[dict[str, Any]], run_dir: Path) -> list[dict[str, Any]]:
    """One row per flow of the run dir: dollars, minutes, compactions and each turn's dollars."""
    flow_of = {path.name: path.parent.parent.name for path in run_dir.glob("*/_flow/*")}
    rows: dict[str, dict[str, Any]] = {}

    def row_of(node: str) -> dict[str, Any]:
        flow = flow_of.get(node, MAIN_FLOW)
        return rows.setdefault(
            flow, {"flow": flow, "usd": 0.0, "seconds": 0.0, "compactions": 0, "unpriced": 0, "estimated": 0, "turns": []}
        )

    for turn in turns:
        if turn.get("name") != "agent_turn":
            continue
        node = str(turn.get("node") or "")
        row = row_of(node)
        usd = turn.get("profile_cost_usd")
        if usd is None:
            usd = turn.get("est_cost_usd")
            row["estimated"] += usd is not None
        row["usd"] = round(row["usd"] + (usd or 0.0), 2)
        row["unpriced"] += usd is None
        row["seconds"] += float(turn.get("profile_duration_ms") or 0.0) / 1000.0
        row["turns"].append({"node": node, "usd": round(usd or 0.0, 2)})
    for node, count in compactions_by_node(run_dir).items():
        row_of(node)["compactions"] += count
    return sorted(rows.values(), key=lambda row: row["flow"])


def flow_costs(run_dir: Path) -> list[dict[str, Any]]:
    """The per-flow rows of one finished run dir, read back from groom by its run id and kept to its own turns."""
    from groom import store

    record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    start = _epoch(record.get("started_at"), float("-inf"))
    end = _epoch(record.get("ended_at"), float("inf"))

    def ours(turn: dict[str, Any]) -> bool:
        if turn.get("run_dir"):
            return Path(str(turn["run_dir"])) == run_dir
        return start <= float(turn.get("start_ts") or 0.0) <= end

    turns = [_priced(turn) for turn in store.run_turn_spans(record["run_id"]) if ours(turn)]
    return flow_rows(turns, run_dir)


def _priced(turn: dict[str, Any]) -> dict[str, Any]:
    """The turn with an estimate at today's rate card when groom stored it before the card knew its model."""
    if turn.get("profile_cost_usd") is not None or turn.get("est_cost_usd") is not None:
        return turn
    from groom import prices

    estimated = prices.estimate(
        str((turn.get("attrs") or {}).get("model") or ""),
        turn.get("profile_input_tokens"),
        turn.get("profile_output_tokens"),
        turn.get("profile_cache_read_tokens"),
        turn.get("profile_cache_write_tokens"),
    )
    return {**turn, "est_cost_usd": estimated}


def _epoch(stamp: Any, default: float) -> float:
    if not isinstance(stamp, str):
        return default
    try:
        return datetime.fromisoformat(stamp).timestamp()
    except ValueError:
        return default


def flow_cost_lines(rows: list[dict[str, Any]]) -> list[str]:
    """One line per flow and a total, or a line saying groom never saw the run's turns."""
    if not any(row["turns"] for row in rows):
        return ["cost: groom holds no turn for this run, so start groom before the round"]
    lines = []
    for row in rows:
        turns = " ".join(f"{turn['node']} ${turn['usd']:.2f}" for turn in row["turns"])
        unpriced = f"  unpriced {row['unpriced']}" if row["unpriced"] else ""
        unpriced += f"  est {row['estimated']}" if row["estimated"] else ""
        lines.append(
            f"{row['flow']}: ${row['usd']:.2f}  {minutes(row['seconds'])}  "
            f"compactions {row['compactions']}{unpriced}  {turns}"
        )
    lines.append(f"total: ${sum(row['usd'] for row in rows):.2f}")
    return lines


def money(rows: list[dict[str, Any]]) -> str:
    """`$0.94`, or `~$0.71` when the estimate is standing in, or `$?` when neither exists."""
    billed = sum(row.get("cost_usd") or 0.0 for row in rows)
    if billed:
        return f"${billed:.2f}"
    estimated = sum(row.get("est_cost_usd") or 0.0 for row in rows)
    return f"~${estimated:.2f}" if estimated else "$?"


def convergence(trials: list[dict[str, Any]]) -> str:
    """The cost half of the headline: `| qa-story 2.1 laps ~$0.94`, pooled over the round."""
    rows = [
        row
        for trial in trials
        for row in (trial.get("laps") or [])
        if row.get("node") == "qa-story"
    ]
    if not rows:
        return ""
    items = sum(row.get("work_items") or 0 for row in rows)
    turns = sum(row.get("turns") or 0 for row in rows)
    return f" | qa-story {turns / items:.1f} laps {money(rows)}" if items else ""


def time_leverage(trials: list[dict[str, Any]]) -> str:
    """`time-leverage: 8% (12m driving / 148m)` — the product-facing share of the round."""
    wall = sum(float((trial.get("timing") or {}).get("wall_s") or 0.0) for trial in trials)
    driving = sum(float((trial.get("timing") or {}).get("driving_s") or 0.0) for trial in trials)
    if not wall:
        return ""
    return (
        f"time-leverage: {driving / wall:.0%} "
        f"({driving / 60:.0f}m driving / {wall / 60:.0f}m)"
    )


def node_table(trials: list[dict[str, Any]]) -> list[str]:
    """The per-node convergence table, pooled over every trial in the round."""
    pooled: dict[str, list[dict[str, Any]]] = {}
    seconds: dict[str, float] = {}
    for trial in trials:
        for row in trial.get("laps") or []:
            pooled.setdefault(str(row.get("node")), []).append(row)
        for node, value in ((trial.get("timing") or {}).get("nodes_s") or {}).items():
            seconds[node] = seconds.get(node, 0.0) + float(value)
    if not pooled:
        return ["no laps recorded — did the runs reach an agent turn?"]

    lines = [f"  {'node':<30} {'items':>5} {'turns':>5} {'exit':>6} {'mean':>5} "
             f"{'max':>4} {'cost$':>8} {'min':>6}"]
    order = sorted(
        pooled.items(),
        key=lambda kv: (kv[0] not in WATCHED, -sum(row.get("turns") or 0 for row in kv[1])),
    )
    for node, rows in order:
        items = sum(row.get("work_items") or 0 for row in rows)
        turns = sum(row.get("turns") or 0 for row in rows)
        if not items or not turns:
            continue
        mark = "*" if node in WATCHED else " "
        lines.append(
            f"{mark} {node:<30} {items:>5} {turns:>5} {items / turns:>5.0%} "
            f"{turns / items:>5.2f} {max(row.get('max_laps') or 0 for row in rows):>4} "
            f"{money(rows):>8} {seconds.get(node, 0.0) / 60:>6.1f}"
        )
    excess = sum(
        (row.get("turns") or 0) - (row.get("work_items") or 0)
        for rows in pooled.values()
        for row in rows
    )
    every = [row for rows in pooled.values() for row in rows]
    lines.append(f"  {'-' * 75}")
    lines.append(
        f"  {'TOTAL':<30} {'':>5} {'':>5} {'':>6} {'':>5} {'':>4} {money(every):>8} "
        f"{'':>6}   ({excess} excess turns)"
    )
    return lines




def minutes(seconds: float) -> str:
    return f"{seconds / 60:.1f}m"


def reliability_lines(rows: list[dict[str, Any]]) -> list[str]:
    lines = ["", "  machinery reliability"]
    if not rows:
        return [*lines, "  no runs recorded yet"]
    for r in rows:
        status = ("STOPPED" if r["stopped"] else "FAILED" if r["failed"]
                  else "waited" if r["waits"] else "asked" if r["questions"] else "repaired" if r["repairs"] else "clean")
        mark = {"clean": "✓", "repaired": "⚠", "asked": "⚠", "waited": "⚠"}.get(status, "✗")
        bits = [f"{r[key]} {key}" for key in ("repairs", "questions") if r[key]]
        bits += [f"{r['waits']} waited for a person"] if r["waits"] else []
        note = f"  ({', '.join(bits)})" if bits else ""
        lines.append(f"  {mark} {str(r['run']):<40} {r['nodes']:>3} nodes  {status}{note}")
        if r["stopped"]:
            lines.append(f"      {r['stopped']}")
    clean = sum(1 for r in rows if not (r["repairs"] or r["questions"] or r["failed"] or r["stopped"]))
    lines.append(f"  {clean}/{len(rows)} run(s) finished with no repair and no question.")
    return lines


def stopped_caveats(rows: list[dict[str, Any]]) -> list[str]:
    """One caveat per run that stopped before its end."""
    return [f"{r['run']} stopped before it finished: {r['stopped']}" for r in rows if r["stopped"]]


def timing_lines(nodes: list[dict[str, Any]]) -> list[str]:
    lines = ["", "  node timing (hangs vs cap-waits)"]
    if not nodes:
        return [*lines, "  no node timing recorded yet"]
    lines.append(f"  {'leaf node':<28}{'active/run':>11}{'cap-wait':>10}{'wall':>8}{'runs':>6}")
    lines.append(f"  {'-' * 63}")
    for n in nodes[:12]:
        lines.append(
            f"  {str(n['node']):<28}{minutes(float(n['active_per_run'])):>11}"
            f"{minutes(float(n['cap_wait'])):>10}{minutes(float(n['longest'])):>8}"
            f"{n['runs']:>6}{' ⚠ HANG?' if n['hang'] else ''}"
        )
    flagged = [n for n in nodes if n["hang"]]
    if flagged:
        lines.append(f"  ⚠ {len(flagged)} leaf node(s) average over 30 min of ACTIVE work per")
        lines.append("  run (cap-wait excluded) — a genuine hang / retry-churn. A per-node")
        lines.append("  ACTIVE-time budget that PAUSES during cap-waits is the fix — never a")
        lines.append("  wall-clock kill, which would cut a legitimate cap-wait.")
    else:
        lines.append("  ✓ no leaf node averaged over 30 min of ACTIVE work per run. Long")
        lines.append("  wall-clocks were cap-wait — healthy: a capped run waits undisturbed.")
    return lines
