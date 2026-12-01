"""Dataclass → JSON projection for the dashboard."""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime
from pathlib import PurePath
from typing import Any

from groom import attend, attend_ledger, gates, localfs, norms, sidecar_hub, state, store
from groom.attention import RULE_EVENTS, AttentionEvent
from groom.models import GateInfo, RunTelemetry, WorkflowContainer, WorkflowState

logger = logging.getLogger(__name__)

STATE_ORDER = {
    WorkflowState.BLOCKED: 0,
    WorkflowState.RUNNING: 1,
    WorkflowState.IDLE: 2,
    WorkflowState.FINISHED: 3,
}

LOG_TRAIL_LIMIT = 60

LIVE_AFTER_S = float(os.environ.get("GROOM_LIVE_AFTER_S", "180"))

SEVERITY_CLASS = {"FATAL": "bad", "ERROR": "bad", "WARNING": "warn"}


def fmt_ts(ts: float) -> str:
    if not ts:
        return "—"
    return datetime.fromtimestamp(ts).strftime("%m-%d %H:%M:%S")


def fmt_clock(ts: float) -> str:
    """Time-of-day only — the log trail is always about the last few minutes."""
    if not ts:
        return "—"
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")


def fmt_duration(seconds: float) -> str:
    seconds = max(0.0, seconds)
    if seconds < 60:
        return f"{seconds:.1f}s"
    if seconds < 3600:
        return f"{int(seconds // 60)}m {int(seconds % 60):02d}s"
    return f"{seconds / 3600:.1f}h"


def question_preview(question: str) -> str:
    """The first line of a gate question that carries content, stripped of its markdown lead-in — what the fleet row shows so a blocked run says *what* it is asking without the operator opening it."""
    for raw_line in question.splitlines():
        line = raw_line.strip().lstrip("#>*-` ").strip()
        if line:
            return line[:140]
    return ""


def matches(wf: WorkflowContainer, query: str) -> bool:
    if not query:
        return True
    query = query.lower()
    haystacks = [wf.name, wf.repo_name, wf.repo_branch, wf.workflow_type, wf.current_node]
    haystacks += [wf.run_id, wf.activity]
    haystacks += [g.file_path for g in reported_gates(wf, telemetry_for(wf))]
    return any(query in (h or "").lower() for h in haystacks)


def repo_label(wf: WorkflowContainer) -> str:
    """The repo a row names: the one its run declares, or for a run on this host the directory it runs in."""
    return repo_text(wf.repo_name or (workspace_name(wf.workspace_volume) if wf.native else ""), wf.repo_branch)


def workspace_name(workspace: str) -> str:
    """The directory name a run's workspace path ends in, or nothing for a run with no workspace."""
    return PurePath(workspace).name if workspace else ""


def repo_text(name: str, branch: str) -> str:
    return f"{name}@{branch}" if name and branch else (name or "—")


def row_id(wf: WorkflowContainer) -> str:
    """The id a list row shows."""
    if wf.native or wf.containerless:
        return wf.run_id or wf.container_id
    return wf.container_id[:4] or "----"


def type_hue(workflow_type: str) -> int:
    """A stable hue per workflow type, so a new kind of workflow gets its own consistent chip color with no CSS change."""
    hue = 0
    for ch in workflow_type:
        hue = (hue * 31 + ord(ch)) % 360
    return hue


def run_id_of(wf: WorkflowContainer) -> str:
    """The telemetry key for a dashboard row."""
    return wf.run_id or wf.container_id


def telemetry_for(wf: WorkflowContainer) -> RunTelemetry | None:
    return state.RUNS.get(run_id_of(wf))


def last_seen_of(tel: RunTelemetry | None) -> float:
    """The latest moment any signal from the run arrived, or 0 with no telemetry."""
    if tel is None:
        return 0.0
    return max(tel.last_heartbeat_ts, tel.last_span_ts, tel.first_seen_ts, tel.last_telemetry_ts)


def silence_of(tel: RunTelemetry | None, now: float) -> float:
    if tel is None:
        return 0.0
    return max(0.0, now - last_seen_of(tel))


def is_live(tel: RunTelemetry | None, now: float, within: float | None = None) -> bool:
    """Is this run's process emitting *right now*, with no more than ``within`` seconds of silence?"""
    if tel is None or tel.terminal:
        return False
    return silence_of(tel, now) <= (LIVE_AFTER_S if within is None else within)


def liveness(wf: WorkflowContainer, tel: RunTelemetry | None, now: float) -> tuple[str, str]:
    """``(class, label)`` for the row's process-liveness chip."""
    if tel is None:
        if wf.state == WorkflowState.FINISHED:
            return "done", "ended"
        return "unknown", ""
    if tel.terminal:
        return "done", tel.terminal
    silence = silence_of(tel, now)
    if silence <= LIVE_AFTER_S:
        return "live", "alive"
    return "dead", f"silent {fmt_duration(silence)}"


def ended_of(tel: RunTelemetry | None) -> dict[str, Any] | None:
    """How a run just ended, read through the one ending mapping History uses, or None while it runs or when its terminal records no ending. ``failed`` is what raises the History badge: a stop the operator asked for and a clean finish do not."""
    from groom import causes, history

    if tel is None or not tel.terminal:
        return None
    ending = history.ending_of(tel.terminal, "GAVE-UP" in tel.fired)
    if ending is None:
        return None
    failed = ending != "success" and not (ending == "interrupted" and tel.error_kind != "fatal")
    return {
        "ending": ending,
        "ending_label": causes.label(history.LABELS[ending], tel.interrupt_cause),
        "ended_ts": tel.terminal_ts,
        "node": tel.current_node,
        "error_class": tel.error_class,
        "failed": failed,
    }


def fleet_rank(wf: WorkflowContainer, live_cls: str) -> int:
    """Blocked first (it is waiting on *you*), then alive, then presumed-dead, then finished — the order in which a run deserves the operator's attention."""
    if wf.state == WorkflowState.BLOCKED:
        return 0
    if wf.state == WorkflowState.FINISHED or live_cls == "done":
        return 3
    return 1 if live_cls == "live" else 2


def exit_hint(wf: WorkflowContainer) -> str:
    """A short ``exited N`` marker for a finished worker whose exit code is known."""
    if wf.state != WorkflowState.FINISHED or wf.exit_code is None:
        return ""
    return f"exited {wf.exit_code}"


def row_mini(
    tel: RunTelemetry | None,
    *,
    wait_kind: str | None = None,
    wait_elapsed_s: float | None = None,
) -> str:
    """The at-a-glance numbers that say whether being in this node is normal: how long it has been open, and how long the agent has been silent."""
    if tel is None and not (wait_kind and wait_elapsed_s):
        return ""
    eff_wait = tel.wait_kind if wait_kind is None and tel is not None else (wait_kind or "")
    eff_wait_elapsed = (
        tel.wait_elapsed_s
        if wait_elapsed_s is None and tel is not None
        else (wait_elapsed_s or 0.0)
    )
    bits = []
    if eff_wait:
        bits.append(f"waiting {eff_wait} {fmt_duration(eff_wait_elapsed)}")
    elif tel is not None and tel.turn_active is True:
        bits.append(f"in turn {fmt_duration(tel.turn_elapsed_s)}")
    elif tel is not None and tel.node_elapsed_s:
        bits.append(f"in node {fmt_duration(tel.node_elapsed_s)}")
    if tel is not None and tel.turn_active is not False and tel.turn_idle_s > 60:
        bits.append(f"agent idle {fmt_duration(tel.turn_idle_s)}")
    return " · ".join(bits)


def started_at(tel: RunTelemetry | None, gauge: str, elapsed: float, now: float) -> float:
    """The wall-clock moment an elapsed gauge began: when the gauge last arrived, less the length it reported."""
    return (tel.gauge_ts.get(gauge, tel.last_telemetry_ts or now) if tel else now) - elapsed


def _wait_started_at(
    tel: RunTelemetry | None, wait_elapsed_s: float, now: float
) -> float:
    if (
        tel is not None
        and "workhorse.wait.elapsed_s" in tel.gauge_ts
        and wait_elapsed_s == tel.wait_elapsed_s
    ):
        return started_at(tel, "workhorse.wait.elapsed_s", wait_elapsed_s, now)
    return now - wait_elapsed_s


def row_clock(
    tel: RunTelemetry | None,
    now: float,
    *,
    wait_kind: str | None = None,
    wait_elapsed_s: float | None = None,
) -> dict[str, Any] | None:
    """The row's ticking clock: what the run is doing, when that began and when the agent last spoke. None when nothing says when a wait began."""
    if tel is None and not wait_elapsed_s:
        return None
    eff_wait = tel.wait_kind if wait_kind is None and tel is not None else (wait_kind or "")
    eff_wait_elapsed = (
        tel.wait_elapsed_s
        if wait_elapsed_s is None and tel is not None
        else (wait_elapsed_s or 0.0)
    )
    if eff_wait:
        label = f"waiting {eff_wait}"
        since = _wait_started_at(tel, eff_wait_elapsed, now)
    elif tel is not None and tel.turn_active is True:
        label = "in turn"
        since = started_at(tel, "workhorse.turn.elapsed_s", tel.turn_elapsed_s, now)
    elif tel is not None and tel.node_elapsed_s:
        label = "in node"
        since = started_at(tel, "workhorse.node.elapsed_s", tel.node_elapsed_s, now)
    else:
        return None
    idle = (
        started_at(tel, "workhorse.turn.idle_s", tel.turn_idle_s, now)
        if tel is not None and tel.turn_active is not False
        else None
    )
    return {"label": label, "since_ts": since, "idle_since_ts": idle}


def gate_dict(gate: GateInfo) -> dict[str, Any]:
    question = gates.extract_question(gate.question) if gate.kind != "machine" else gate.question
    return {
        "file_path": gate.file_path,
        "question": question,
        "preview": question_preview(question),
        "status": gate.status,
        "kind": gate.kind,
    }


def gates_of(wf: WorkflowContainer) -> list[GateInfo]:
    return sorted(wf.gates.values(), key=lambda g: g.file_path)


def reported_gates(
    wf: WorkflowContainer, tel: RunTelemetry | None, now: float | None = None
) -> list[GateInfo]:
    """Pending gates read live from the control socket, falling back to latest heartbeat or legacy container push."""
    _, _, found = gates.resolve_block(wf, tel, now=now)
    return found


def run_row(
    wf: WorkflowContainer, tel: RunTelemetry | None = None, now: float | None = None
) -> dict[str, Any]:
    """A fleet row projected with live control-socket block resolution."""
    now = now if now is not None else time.time()
    live_cls, live_label = liveness(wf, tel, now)
    wait_kind, wait_elapsed_s, found_gates = gates.resolve_block(wf, tel, now=now)
    row_state = _row_state(wf, tel, wait_kind=wait_kind)
    gate_path = found_gates[0].file_path if found_gates else ""
    hint = exit_hint(wf)
    age = silence_of(tel, now)
    return {
        "id": wf.container_id,
        "run_id": run_id_of(wf),
        "name": wf.name,
        "repo": repo_label(wf),
        "row_id": row_id(wf),
        "type": wf.workflow_type,
        "type_hue": type_hue(wf.workflow_type),
        "state": row_state,
        "live": live_cls,
        "live_label": live_label,
        "last_seen_ts": last_seen_of(tel),
        "silence_s": age,
        "telemetry_age_s": age,
        "node": tel.current_node if tel else wf.current_node,
        "node_elapsed_s": tel.node_elapsed_s if tel else 0.0,
        "wait_kind": wait_kind,
        "wait_elapsed_s": wait_elapsed_s if wait_kind else 0.0,
        "turn_active": tel.turn_active if tel else None,
        "turn_elapsed_s": tel.turn_elapsed_s if tel else 0.0,
        "turn_idle_s": tel.turn_idle_s if tel else 0.0,
        "mini": row_mini(tel, wait_kind=wait_kind, wait_elapsed_s=wait_elapsed_s),
        "clock": row_clock(tel, now, wait_kind=wait_kind, wait_elapsed_s=wait_elapsed_s),
        "activity": tel.activity if tel else wf.activity,
        "doing": (
            gate_path
            if gate_path
            else (tel.activity if tel else "")
            or (tel.current_node if tel else "")
        ),
        "question": "",
        "gate_path": gate_path,
        "gate_count": len(found_gates),
        "exit_code": wf.exit_code,
        "exit_hint": hint,
        "pid": tel.pid if (tel and tel.pid) else wf.pid,
        "native": bool(wf.native),
        "containerless": bool(wf.containerless),
        "sidecar": sidecar_hub.get(wf.container_id) is not None,
        "checkout": bool(wf.native) and localfs.is_local_dir(wf.workspace_volume),
        "figures": tel.figures if tel else None,
        "ended": ended_of(tel),
        "rank": fleet_rank_for(row_state, live_cls),
    }


def _row_state(
    wf: WorkflowContainer,
    tel: RunTelemetry | None,
    *,
    wait_kind: str | None = None,
) -> str:
    """The row's state: finished once the run ended or its process exited, else its live block, else what telemetry or the row says."""
    if wf.state == WorkflowState.FINISHED or (tel is not None and tel.terminal):
        return WorkflowState.FINISHED.value
    eff_wait = (
        gates.resolve_block(wf, tel)[0] if wait_kind is None else wait_kind
    )
    if eff_wait in ("operator", "machine"):
        return WorkflowState.BLOCKED.value
    return WorkflowState.RUNNING.value if tel is not None else wf.state.value


def fleet_rank_for(state: str, live_cls: str) -> int:
    """Blocked first (it is waiting on *you*), then alive, then presumed-dead, then finished — the order in which a run deserves the operator's attention."""
    if state == WorkflowState.BLOCKED.value:
        return 0
    if state == WorkflowState.FINISHED.value or live_cls == "done":
        return 3
    return 1 if live_cls == "live" else 2


def fleet_rows(
    workflows: list[WorkflowContainer], query: str = "", now: float | None = None
) -> list[dict[str, Any]]:
    """The fleet in display order: blocked first, then alive, then presumed-dead, then finished; ties broken by name so the list does not shuffle on a tick."""
    now = now if now is not None else time.time()
    rows = [run_row(wf, telemetry_for(wf), now) for wf in workflows if matches(wf, query)]
    rows.sort(key=lambda row: (row["rank"], row["name"]))
    return rows


def status_bar(workflows: list[WorkflowContainer]) -> dict[str, Any]:
    counts = {s.value: 0 for s in WorkflowState}
    repos: set[str] = set()
    for wf in workflows:
        counts[_row_state(wf, telemetry_for(wf))] += 1
        repos.add(repo_label(wf))
    return {"counts": counts, "repos": len(repos), "workers": len(workflows)}


def attend_summary() -> dict[str, Any]:
    """The attendant's status, small enough to ride every ``state`` frame."""
    try:
        latest = attend_ledger.attend_latest_by_run()
    except Exception:
        logger.exception("attend: could not read the latest attendant rows")
        latest = {}
    by_run = {
        run_id: {
            "job_id": row.get("job_id", ""),
            "session_id": (list(row.get("session_ids") or []) or [""])[-1],
            "status": row.get("status", ""),
            "kind": row.get("kind", ""),
            "reason": row.get("reason", ""),
            "started_at": row.get("started_at", 0),
            "ended_at": row.get("ended_at"),
        }
        for run_id, row in latest.items()
    }
    rev = 0.0
    for row in latest.values():
        rev = max(rev, float(row.get("started_at") or 0), float(row.get("ended_at") or 0))
    return {"mode": attend.mode(), "by_run": by_run, "rev": rev, "count": len(by_run)}


def attention_events(workflows: list[WorkflowContainer]) -> list[AttentionEvent]:
    """Current attention conditions, including telemetry without a visible row."""
    events: list[AttentionEvent] = []
    wf_by_run = {run_id_of(wf): wf for wf in workflows}
    for tel in state.RUNS.values():
        wf = wf_by_run.get(tel.run_id) or state.WORKFLOWS.get(tel.run_id)
        wait_kind, _, found_gates = gates.resolve_block(wf, tel)
        rules = set(tel.fired)
        if tel.terminal:
            rules.add("ENDED")
            rules.discard("BLOCKED")
            rules.discard("WAITING")
        elif wait_kind == "operator":
            rules.add("BLOCKED")
        else:
            rules.discard("BLOCKED")
            rules.discard("WAITING")
        gate_question = (
            found_gates[0].question if found_gates else tel.wait_gate_question
        )
        gate_path = (
            found_gates[0].file_path if found_gates else tel.wait_gate_path
        )
        for rule in sorted(rules):
            if rule in RULE_EVENTS:
                events.append(AttentionEvent(
                    run_id=tel.run_id, event=RULE_EVENTS[rule], node=tel.current_node,
                    question=gate_question if rule == "BLOCKED" else "",
                    gate_path=gate_path if rule == "BLOCKED" else "",
                    terminal=tel.terminal,
                ))
    for wf in workflows:
        if telemetry_for(wf) is not None:
            continue
        for gate in reported_gates(wf, None):
            if gate.kind in ("", "operator"):
                events.append(AttentionEvent(
                    run_id=run_id_of(wf), event="blocked", node=wf.current_node,
                    question=gate.question, gate_path=gate.file_path,
                ))
        if wf.state == WorkflowState.FINISHED:
            events.append(AttentionEvent(
                run_id=run_id_of(wf), event="ended", node=wf.current_node,
                message=f"workflow exited with code {wf.exit_code}",
            ))
    return events


def fleet_meta(workflows: list[WorkflowContainer]) -> dict[str, Any]:
    """Everything in the fleet payload that is not a row: the scanning flag, attention list, status bar, store health and attendant summary."""
    return {
        "scanning": bool(state.SCANNING),
        "attention": [event.model_dump() for event in attention_events(workflows)],
        "status": status_bar(workflows),
        "store": store.health_dict(),
        "attend": attend_summary(),
        "revs": dict(state.REVS),
    }


def state_message(
    workflows: list[WorkflowContainer], query: str = "", now: float | None = None
) -> dict[str, Any]:
    """The whole fleet as one payload — pushed on the socket *and* returned by ``GET /api/state``."""
    now = now if now is not None else time.time()
    return {
        "type": "state",
        "ts": now,
        "v": state.FLEET_V,
        "runs": fleet_rows(workflows, query, now),
        **fleet_meta(workflows),
    }


def run_message(
    wf: WorkflowContainer, tel: RunTelemetry | None = None, now: float | None = None
) -> dict[str, Any]:
    """A single-run delta."""
    if tel is None:
        tel = telemetry_for(wf)
    now = now if now is not None else time.time()
    return {"type": "run", "ts": now, "run": run_row(wf, tel, now)}


def answer_rejected_message(container_id: str, file_path: str, reason: str) -> dict[str, Any]:
    """The refusal of one answer, addressed to the tab that sent it alone."""
    return {"type": "answer_rejected", "id": container_id, "file_path": file_path, "reason": reason}


def repo_entries(
    entries: list[tuple[WorkflowContainer, list[str]]],
) -> list[dict[str, Any]]:
    """One group per container, each carrying the checkouts found on its volume."""
    groups = []
    for wf, repo_dirs in sorted(entries, key=lambda e: (STATE_ORDER[e[0].state], e[0].name)):
        groups.append(
            {
                "container": wf.container_id,
                "name": wf.name,
                "state": wf.state.value,
                "type": wf.workflow_type,
                "type_hue": type_hue(wf.workflow_type),
                "repos": [
                    {"repo": repo, "label": f"{wf.name}/{repo}" if repo else wf.name}
                    for repo in (repo_dirs or [""])
                ],
            }
        )
    return groups


def handle(wf: WorkflowContainer) -> str:
    """The id the detail pane shows — whole, not a fragment."""
    return (wf.run_id or wf.container_id) if wf.native or wf.containerless else wf.container_id[:12]


def cli_label(tel: RunTelemetry | None) -> str:
    """The agent CLI the run's last turn actually used, and the model it drove."""
    if tel is None or not tel.backend:
        return ""
    return f"{tel.backend} {tel.model}".strip()


def head(
    wf: WorkflowContainer, tel: RunTelemetry | None = None, now: float | None = None
) -> dict[str, Any]:
    """The activity line at the top of the detail pane — what this run is doing right now."""
    now = now if now is not None else time.time()
    live_cls, live_label = liveness(wf, tel, now)
    if live_cls == "dead":
        live_label = "silent"
    return {
        "id": wf.container_id,
        "handle": handle(wf),
        "state": _row_state(wf, tel),
        "type": wf.workflow_type,
        "type_hue": type_hue(wf.workflow_type),
        "repo": repo_label(wf),
        "live": live_cls,
        "live_label": live_label,
        "last_seen_ts": last_seen_of(tel),
        "node": tel.current_node if tel else wf.current_node,
        "pid": tel.pid if tel else wf.pid,
        "cli": cli_label(tel),
        "exit_hint": exit_hint(wf),
        "exit_ok": wf.exit_code == 0,
        "activity": tel.activity if tel else wf.activity,
        "worktree": tel.worktree if tel else "",
        "checkout": wf.workspace_volume if wf.native else "",
    }


def _since_cell(key: str, since: float, suffix: str) -> dict[str, Any]:
    """A cell that counts time from a moment the client draws, so the figure never goes stale between pushes."""
    if not since:
        return {"key": key, "value": "—"}
    return {"key": key, "value": "", "since_ts": since, "suffix": suffix}


def metrics(
    wf: WorkflowContainer,
    tel: RunTelemetry | None = None,
    facts: dict[str, Any] | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    """The numbers worth having on screen while deciding whether to intervene."""
    now = now if now is not None else time.time()
    facts = facts or {}
    if tel is None and not facts:
        return {"empty": True, "cells": [], "alerts": [], "run_dir": ""}

    node = tel.current_node if tel else str(facts.get("node") or "")
    elapsed = tel.node_elapsed_s if tel else float(facts.get("node_elapsed_s") or 0.0)
    idle = tel.turn_idle_s if tel else float(facts.get("turn_idle_s") or 0.0)
    turn_active = tel.turn_active if tel else facts.get("turn_active")
    turn_elapsed = tel.turn_elapsed_s if tel else float(facts.get("turn_elapsed_s") or 0.0)
    live_wait, live_wait_elapsed, _ = gates.resolve_block(wf, tel, now=now)
    wait_kind = live_wait or ("" if tel is not None else str(facts.get("wait_kind") or ""))
    wait_elapsed = (
        live_wait_elapsed
        if live_wait
        else (0.0 if tel is not None else float(facts.get("wait_elapsed_s") or 0.0))
    )
    last_beat = tel.last_heartbeat_ts if tel else float(facts.get("last_beat_ts") or 0.0)
    started = tel.first_seen_ts if tel else float(facts.get("first_ts") or 0.0)

    cells = [
        {"key": "node", "value": node or "—"},
        {"key": "in node", "value": fmt_duration(elapsed) if elapsed else "—"},
        {"key": "wait", "value": wait_kind or "—"},
        {"key": "in wait", "value": fmt_duration(wait_elapsed) if wait_kind else "—"},
        {"key": "in turn", "value": fmt_duration(turn_elapsed) if turn_active else "—"},
        {
            "key": "agent idle",
            "value": fmt_duration(idle) if turn_active is not False and idle else "—",
        },
    ]
    gas = tel.gas if tel and tel.gas is not None else facts.get("gas")
    if gas is not None:
        cells.append({"key": "gas", "value": f"{float(gas):g}"})
    cells.append(_since_cell("last beat", last_beat, " ago"))
    cells.append(_since_cell("uptime", started, ""))
    if facts.get("span_count") is not None:
        cells.append({"key": "spans", "value": str(facts.get("span_count") or 0)})
    errors = int(facts.get("error_count") or 0)
    cells.append({"key": "errors", "value": str(errors), "cls": "bad" if errors else ""})
    if tel is not None and tel.pid:
        cells.append({"key": "pid", "value": str(tel.pid)})
    return {
        "empty": False,
        "cells": cells,
        "alerts": sorted(tel.fired if tel else ()),
        "run_dir": (tel.run_dir if tel else "") or str(facts.get("run_dir") or ""),
    }


def log_lines(logs: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """The run's log lines, newest first — the trail that says *what* the current node has been doing, once the metrics have said it is stuck."""
    lines = []
    for row in (logs or [])[:LOG_TRAIL_LIMIT]:
        severity = str(row.get("severity") or "INFO").upper()
        lines.append(
            {
                "ts": fmt_clock(float(row.get("ts") or 0)),
                "level": severity[:4],
                "severity": severity,
                "cls": SEVERITY_CLASS.get(severity, ""),
                "node": str(row.get("node") or ""),
                "body": str(row.get("body") or ""),
            }
        )
    return lines


PLAN_MARKS = {"completed": "x", "in_progress": "~"}


def _content_text(items: Any) -> str:
    """The text an ACP tool-call content list carries: text items verbatim, diff items as their path with both sides."""
    parts = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "diff":
            parts.append(
                f"{item.get('path', '')}\n--- old\n{item.get('oldText') or ''}"
                f"\n+++ new\n{item.get('newText') or ''}"
            )
        else:
            inner = item.get("content")
            text = inner.get("text") if isinstance(inner, dict) else None
            if text:
                parts.append(str(text))
    return "\n\n".join(parts)


def transcript_entry(update: dict[str, Any]) -> dict[str, Any]:
    """One ACP update as the attendant view's entry shape, so the pane reuses its components."""
    kind = str(update.get("sessionUpdate") or "")
    if kind in ("user_message_chunk", "agent_message_chunk", "agent_thought_chunk"):
        content = update.get("content")
        text = str(content.get("text") or "") if isinstance(content, dict) else ""
        role = {
            "user_message_chunk": "user",
            "agent_message_chunk": "assistant",
            "agent_thought_chunk": "thought",
        }[kind]
        return {"kind": "message", "role": role, "text": text, "collapsed": role == "user"}
    if kind == "plan":
        entries = update.get("entries")
        rows = [row for row in entries if isinstance(row, dict)] if isinstance(entries, list) else []
        text = "\n".join(
            f"- [{PLAN_MARKS.get(str(row.get('status')), ' ')}] {row.get('content', '')}"
            for row in rows
        )
        return {"kind": "message", "role": "plan", "text": text, "collapsed": False}
    if kind == "truncated":
        return {"kind": "divider", "label": f"transcript truncated at {update.get('bytes', 0)} bytes"}
    status = str(update.get("status") or "")
    raw = update.get("rawInput")
    return {
        "kind": "tool",
        "name": str(update.get("title") or update.get("toolCallId") or "tool call"),
        "summary": " · ".join(part for part in (str(update.get("kind") or ""), status) if part),
        "detail": json.dumps(raw, indent=2) if raw else "",
        "result": _content_text(update.get("content")) or str(update.get("rawOutput") or ""),
        "failed": status == "failed",
    }


TURN_SPAN = "agent_turn"


def _turn_line(
    slug: str, rows: list[dict[str, Any]], spans: list[dict[str, Any]]
) -> tuple[float, dict[str, Any]]:
    """One turn's group: its entries oldest first, with the status of its last ``agent_turn`` span and the time its attempts took, or the moment it started while it runs."""
    ordered = sorted(rows, key=lambda row: float(row["ts"]))
    started_ts: float | None = None
    if spans:
        last = max(spans, key=lambda span: float(span["end_ts"]))
        failed = last["status"] == "ERROR"
        status = "failed" if failed else "done"
        ts = float(last["end_ts"])
        duration: str | None = fmt_duration(ts - min(float(span["start_ts"]) for span in spans))
    else:
        failed = False
        status = "running"
        duration = None
        started_ts = float(ordered[0]["ts"])
        ts = float(ordered[-1]["ts"])
    line = {
        "ts": fmt_ts(ts), "kind": "turn", "level": "TURN", "node": str(ordered[0].get("node") or ""),
        "body": "", "cls": "bad" if failed else "", "severity": "", "key": slug, "slug": slug,
        "status": status, "duration": duration, "started_ts": started_ts,
        "entries": [{**transcript_entry(row["update"]), "key": row.get("key")} for row in ordered],
    }
    return ts, line


def metric_text(row: dict[str, Any]) -> str:
    name = str(row["name"]).removeprefix("workhorse.")
    value = float(row["value"])
    label = name.replace("_s", "").replace("_", " ").replace(".", " ")
    wait = str((row.get("attrs") or {}).get("wait_kind") or "")
    if wait and name.startswith("wait."):
        label = f"{wait} {label}"
    amount = fmt_duration(value) if name.endswith("_s") else f"{value:g}"
    return f"{label}: {amount}"


def history_lines(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """History describes timestamped observations, never the run's current state."""
    turns: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row["kind"] == "transcript" and row.get("slug"):
            turns.setdefault(str(row["slug"]), []).append(row)
    spans: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row["kind"] == "span" and row.get("name") == TURN_SPAN and row.get("slug") in turns:
            spans.setdefault(str(row["slug"]), []).append(row)
    placed: list[tuple[float, dict[str, Any]]] = []
    for slug, entries in turns.items():
        placed.append(_turn_line(slug, entries, spans.get(slug, [])))
    for row in rows:
        kind = row["kind"]
        node = str(row.get("node") or "")
        if kind == "transcript":
            continue
        if kind == "metric":
            node = str((row.get("attrs") or {}).get("node") or "")
            body = metric_text(row)
        elif kind == "span":
            duration = fmt_duration(float(row["end_ts"]) - float(row["start_ts"]))
            body = f"{row['name']} · {row['status']} · {duration}"
        else:
            body = str(row.get("body") or "")
        line = {
            "ts": fmt_ts(float(row["ts"])), "kind": kind, "level": kind.upper(), "node": node,
            "body": body, "cls": SEVERITY_CLASS.get(str(row.get("severity") or ""), ""),
            "severity": str(row.get("severity") or ""),
        }
        if kind == "span" and any(span is row for span in spans.get(str(row.get("slug")), [])):
            line["absorbed"] = True
        placed.append((float(row["ts"]), line))
    placed.sort(key=lambda item: item[0], reverse=True)
    return [line for _, line in placed]


def run_live(
    wf: WorkflowContainer,
    tel: RunTelemetry | None = None,
    facts: dict[str, Any] | None = None,
    logs: list[dict[str, Any]] | None = None,
    now: float | None = None,
    *, history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """The clock-refreshable half of a detail pane: what changes while you watch it."""
    now = now if now is not None else time.time()
    return {
        "head": head(wf, tel, now),
        "metrics": metrics(wf, tel, facts, now),
        "logs": log_lines(logs),
        "history": history_lines(history or []),
    }


def running_node(
    wf: WorkflowContainer,
    tel: RunTelemetry | None = None,
    facts: dict[str, Any] | None = None,
    now: float | None = None,
) -> dict[str, Any] | None:
    """The node the run is in now, and whether it is held at a wait, for the Overview's tree."""
    facts = facts or {}
    now = now if now is not None else time.time()
    live_wait, live_wait_elapsed, _ = gates.resolve_block(wf, tel, now=now)
    if _row_state(wf, tel, wait_kind=live_wait) == WorkflowState.FINISHED.value:
        return None
    node = tel.current_node if tel else str(facts.get("node") or wf.current_node or "")
    if not node:
        return None
    elapsed = tel.node_elapsed_s if tel else float(facts.get("node_elapsed_s") or 0.0)
    wait_kind = live_wait or ("" if tel is not None else str(facts.get("wait_kind") or ""))
    wait_elapsed = (
        live_wait_elapsed
        if live_wait
        else (0.0 if tel is not None else float(facts.get("wait_elapsed_s") or 0.0))
    )
    since = (
        _wait_started_at(tel, wait_elapsed, now)
        if wait_kind
        else started_at(tel, "workhorse.node.elapsed_s", elapsed, now)
    )
    return {
        "node": node,
        "flow": tel.current_flow if tel else "",
        "state": tel.current_state if tel else "",
        "elapsed_s": elapsed,
        "wait_kind": wait_kind,
        "wait_elapsed_s": wait_elapsed,
        "since_ts": since,
        "node_since_ts": started_at(tel, "workhorse.node.elapsed_s", elapsed, now),
    }


def run_workflow(wf: WorkflowContainer, tel: RunTelemetry | None = None) -> str:
    """The workflow name the norm is keyed by: the one the run's spans carry, else the row's type."""
    return (tel.workflow if tel and tel.workflow else "") or wf.workflow_type


def running_strip(
    wf: WorkflowContainer,
    tel: RunTelemetry | None = None,
    facts: dict[str, Any] | None = None,
    now: float | None = None,
) -> dict[str, Any] | None:
    """The strip above the Overview: where the run is, how long this turn, step or wait has lasted, and the norm for it.

    Every count is a server timestamp, so the browser counts up from it between pushes. The norm comes from the cache only.
    """
    now = now if now is not None else time.time()
    running = running_node(wf, tel, facts, now)
    if running is None:
        return None
    facts = facts or {}

    turn_active = tel.turn_active if tel else facts.get("turn_active")
    beat = tel.last_heartbeat_ts if tel else float(facts.get("last_beat_ts") or 0.0)
    node = running["node"]
    idle_since: float | None = None
    norm: dict[str, Any] | None = None
    if running["wait_kind"]:
        kind = "wait"
        started = running["since_ts"]
        idle_since = started
    else:
        if turn_active is True:
            elapsed = tel.turn_elapsed_s if tel else float(facts.get("turn_elapsed_s") or 0.0)
            idle = tel.turn_idle_s if tel else float(facts.get("turn_idle_s") or 0.0)
            started = started_at(tel, "workhorse.turn.elapsed_s", elapsed, now)
            idle_since = started_at(tel, "workhorse.turn.idle_s", idle, now)
        else:
            started = running["since_ts"]
        cached = norms.cached(run_workflow(wf, tel), node)
        if turn_active is True:
            kind = "turn"
            norm = norms.reading(cached["turn"]) if cached else None
        else:
            known = cached.get("node", {}).get("kind") if cached else None
            kind = {"agent": "between", "step": "step"}.get(known or "", "node")
            if cached is None:
                norm = None
            elif known:
                norm = norms.reading(cached["turn" if known == "agent" else "step"])
            else:
                norm = {"median_s": None, "runs": 0}
    return {
        "node": node,
        "kind": kind,
        "wait_kind": running["wait_kind"],
        "started_ts": started,
        "node_since_ts": running["node_since_ts"],
        "idle_since_ts": idle_since,
        "beat_ts": beat or None,
        "norm": norm,
    }


def run_detail(
    wf: WorkflowContainer,
    tel: RunTelemetry | None = None,
    facts: dict[str, Any] | None = None,
    logs: list[dict[str, Any]] | None = None,
    now: float | None = None,
    *, history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """One run, top to bottom: what it is doing, the gates you can answer, its live metrics, its log trail."""
    now = now if now is not None else time.time()
    found_gates = reported_gates(wf, tel, now=now)
    return {
        "found": True,
        "id": wf.container_id,
        "run_id": run_id_of(wf),
        "state": _row_state(wf, tel),
        "node": tel.current_node if tel else wf.current_node,
        "gates": [gate_dict(gate) for gate in found_gates],
        "running": running_node(wf, tel, facts, now),
        "strip": running_strip(wf, tel, facts, now),
        "ended": ended_of(tel),
        **run_live(wf, tel, facts, logs, now, history=history),
    }


def detail_message(
    wf: WorkflowContainer,
    tel: RunTelemetry | None = None,
    facts: dict[str, Any] | None = None,
    logs: list[dict[str, Any]] | None = None,
    now: float | None = None,
    *, history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """A pushed detail refresh, addressed to the tabs watching this one run."""
    now = now if now is not None else time.time()
    return {
        "type": "detail",
        "ts": now,
        "id": wf.container_id,
        "detail": run_detail(wf, tel, facts, logs, now, history=history),
    }


EXT_LANG = {
    "js": "javascript", "mjs": "javascript", "cjs": "javascript", "jsx": "javascript",
    "ts": "typescript", "tsx": "typescript", "py": "python", "rb": "ruby", "go": "go",
    "rs": "rust", "java": "java", "kt": "kotlin", "c": "c", "h": "c", "cpp": "cpp",
    "cc": "cpp", "hpp": "cpp", "cs": "csharp", "php": "php", "swift": "swift",
    "scala": "scala", "sh": "bash", "bash": "bash", "zsh": "bash", "yml": "yaml",
    "yaml": "yaml", "json": "json", "toml": "ini", "ini": "ini", "cfg": "ini",
    "md": "markdown", "markdown": "markdown", "html": "xml", "xml": "xml",
    "svg": "xml", "vue": "xml", "css": "css", "scss": "scss", "less": "less",
    "sql": "sql", "lua": "lua", "pl": "perl", "r": "r", "dart": "dart",
}


def file_lang(path: str) -> str:
    """The highlight.js language for a path, by extension (or by whole name for the extensionless files that still have a grammar)."""
    base = path.split("/")[-1].lower()
    if base == "dockerfile":
        return "dockerfile"
    if base == "makefile":
        return "makefile"
    _, dot, ext = base.rpartition(".")
    return EXT_LANG.get(ext, "") if dot else ""


