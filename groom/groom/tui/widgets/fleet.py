from __future__ import annotations

import time

from rich.text import Text

from groom.tui import store as client
from groom.tui.clean import clean
from groom.tui.connection import Connection
from groom.tui.figures import span, usd
from groom.tui.link import Frame

PHASE_GLYPH = {"live": "●", "stale": "◐", "reconnecting": "◌", "offline": "○"}
PHASE_STYLE = {"live": "green", "stale": "yellow", "reconnecting": "yellow", "offline": "red"}
SCANNING_TEXT = "Discovering containers…"
NO_MATCH_TEXT = "No run matches “{query}”."
INDENT = " " * 7
IDLE_S = 60
EMPTY_TEXT = "No workhorse runs — nothing is running."


def status_text(connection: Connection, store: client.Store) -> Text:
    text = Text(no_wrap=True, overflow="ellipsis")
    text.append(f"{PHASE_GLYPH[connection.phase]} {connection.phase}", style=f"bold {PHASE_STYLE[connection.phase]}")
    counts = store.status.get("counts") or {}
    total = store.status.get("workers", len(store.runs))
    text.append(f"  {total} runs")
    for name in ("blocked", "running", "idle", "finished"):
        if counts.get(name):
            text.append(f" · {counts[name]} {name}")
    if not store.runs:
        text.append("  " + (SCANNING_TEXT if store.scanning else EMPTY_TEXT))
    elif store.query.strip():
        shown = len(client.filter_runs(store.runs, store.query))
        text.append(f"  filter: {clean(store.query.strip())}  {shown} of {len(store.runs)}")
    return text


def span_label(since: float, now: float | None = None) -> str:
    secs = max(0, round((time.time() if now is None else now) - since))
    if secs < 60:
        return f"{secs}s"
    if secs < 3600:
        return f"{secs // 60}m"
    return f"{secs // 3600}h"


def status_label(row: Frame) -> str:
    return clean(row.get("status_label"))


def _doing(row: Frame, now: float) -> Text:
    ended, held = row.get("ended"), row.get("clock")
    if ended:
        doing = "finished" if ended["ending"] == "success" else clean(ended["ending_label"])
        if ended["ending"] != "success" and ended.get("node"):
            doing += f" at {clean(ended['node'])}"
        aside = f"ended {span(now - ended['ended_ts'])} ago"
    else:
        doing = clean(row.get("doing") or row.get("node") or "")
        aside = clean(row.get("mini"))
        if held:
            idle = now - held["idle_since_ts"] if held.get("idle_since_ts") is not None else 0
            aside = f"{clean(held['label'])} {span(now - held['since_ts'])}"
            aside += f" · agent idle {span(idle)}" if idle > IDLE_S else ""
    return Text.assemble(doing, "  " if doing and aside else "", (aside, "dim"))


def _figures(figures: Frame) -> Text:
    if not figures["finished"]:
        text = Text("no cost yet", style="dim")
    elif not figures["reports_cost"]:
        text = Text("no cost reported", style="yellow")
    else:
        text = Text(usd(figures["cost_usd"]))
        text.append(f" {figures['priced_turns']}/{figures['turns']} priced", style="dim")
    text.append(f"  {span(figures['active_s'])} active", style="dim")
    if figures.get("items_total"):
        text.append(f"  {figures['items_done']}/{figures['items_total']} items", style="dim")
    return text


def row_text(row: Frame, now: float | None = None) -> Text:
    at = time.time() if now is None else now
    text = Text(no_wrap=True, overflow="ellipsis")
    if int(row.get("gate_count") or 0) > 0:
        text.append("▲ gate ", style="bold yellow")
    else:
        text.append("       ")
    text.append(f"{status_label(row) or 'unknown':<12}")
    text.append(clean(row.get("name")), style="bold")
    lines = [_doing(row, at), Text(clean(row.get("question")).split("\n")[0], style="yellow")]
    if row.get("figures"):
        lines.append(_figures(row["figures"]))
    for line in lines:
        if line.plain:
            text.append("\n" + INDENT).append_text(line)
    return text
