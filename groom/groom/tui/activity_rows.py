from __future__ import annotations

from rich.text import Text

from groom.tui.activity import Filters, Line, Timeline
from groom.tui.clean import clean
from groom.tui.figures import clock, entry_span, ordinal, plural, round_span, span, usd
from groom.tui.link import Frame

MARKS = {
    "failed": ("✕", "red", "failed step"), "gate": ("?", "yellow", "operator gate"),
    "retry": ("!", "yellow", "backend retry"), "churn": ("!", "yellow", "churn alert"),
    "interrupted": ("!", "yellow", "step interrupted"), "step": ("✓", "green", "step passed"),
    "doing": ("●", "green", "step running"), "log": ("·", "dim", "log line"),
}
LOG_STYLE = {"ERROR": "red", "FATAL": "red", "WARNING": "yellow"}
STATE_STYLE = {"running": "green", "in progress": "green", "failed": "red"}
NO_RECORD = "ended with no record"


def pass_title(flow: str, number: int) -> str:
    if not flow:
        return "outside any flow"
    return f"{clean(flow)} · {ordinal(number)} pass" if number else clean(flow)


def turn_span(row: Frame, now: float) -> str:
    if row["status"] == "running":
        return span(now - row["started_ts"])
    return round_span(row["duration_s"] or 0)


def _turn(line: Line, now: float) -> Text:
    row, text = line.data, Text()
    status = row["status"]
    style = "green" if status == "running" else "red" if line.problem else "yellow" if status == "interrupted" else ""
    text.append(clock(row["started_ts"])[:5] + " ", style="dim")
    text.append("● " if status == "running" else "◆ ", style=style or "cyan")
    text.append(clean(row["node"]), style=f"bold {style}".strip())
    if status == "unrecorded":
        return text.append(f"  {NO_RECORD}", style="dim")
    cost = "" if row["cost_usd"] is None else f" · {usd(row['cost_usd'])}"
    text.append(f"  {turn_span(row, now)}{cost}", style="dim")
    said = f"in transcript: {clean(line.hit)}" if line.hit else clean(row["result"])
    return text.append(f"  {said}" if said else "")


def _entry(entry: Frame, now: float) -> Text:
    mark, style, _ = MARKS[entry["kind"]]
    text = Text(clock(entry["ts"])[:5] + " ", style="dim")
    text = Text.assemble(text, (f"{mark} ", style), clean(entry["name"]))
    if entry["kind"] == "doing" or entry.get("open"):
        text.append(f"  {span(now - entry['ts'])}", style="dim")
    elif entry.get("duration_s"):
        text.append(f"  {entry_span(entry['duration_s'])}", style="dim")
    said = {"step": "passed", "doing": "running"}.get(entry["kind"]) or clean(entry.get("result"))
    tone = LOG_STYLE.get(str(entry.get("level")), "") if entry["kind"] == "log" else ""
    return text.append(f"  {said}" if said else "", style=tone)


def _group(line: Line, title: str, state: str) -> Text:
    group = line.data
    text = Text.assemble("▾ " if line.open else "▸ ", (title, "bold"))
    text.append(f"  {state}" if state else "", style=STATE_STYLE.get(state, "dim"))
    text.append(f"  {span(group['time_s'])}", style="dim")
    return text.append("" if group["cost_usd"] is None else f" · {usd(group['cost_usd'])}", style="dim")


def _body(line: Line, now: float) -> Text:
    if line.kind == "older":
        hidden = plural(line.data["older"], "older work item is", "older work items are")
        return Text(f"{hidden} not shown. Enter shows more of them.", style="yellow")
    if line.kind == "item":
        return _group(line, clean(line.data["work_id"]) or "outside any work item", line.state)
    if line.kind == "pass":
        state = {"open": "in progress", "running": "running", "failed": "failed"}.get(line.state, "")
        return _group(line, pass_title(line.data["flow"], line.data["pass"]), state)
    if line.kind == "fold":
        counted = plural(line.data["count"], "step", "steps")
        mark = "▾" if line.open else "▸"
        return Text(f"{mark} {counted} · {entry_span(line.data['time_s'])} · all passed", style="dim")
    return _turn(line, now) if line.kind == "turn" else _entry({"kind": "step", **line.data}, now)


def line_text(line: Line, now: float, needle: str = "") -> Text:
    text = Text("  " * line.depth, no_wrap=True, overflow="ellipsis").append_text(_body(line, now))
    text.plain = text.plain.replace("\n", " ")
    if needle:
        text.highlight_words([needle], "reverse", case_sensitive=False)
    return text


def bar_text(timeline: Timeline, filters: Filters, item: str, raw: bool) -> Text:
    text = Text()
    controls = (
        (f"Problems {timeline.problems}", "x", filters.problems), (f"Steps {timeline.steps}", "s", filters.steps),
        (f"Logs {timeline.logs}", "l", filters.logs), (item or "All work items", "i", bool(item)),
        ("Search", "/", bool(filters.needle)), ("Raw", "w", raw),
    )
    for label, key, on in controls:
        text.append(f"[{label}]" if on else f" {label} ", style="bold reverse" if on else "")
        text.append(f"({key}) ", style="dim")
    return text


def follow_text(follow: bool, new: int) -> Text:
    if follow:
        return Text("● Following the newest", style="green")
    arrived = f"{new} new · " if new else ""
    return Text(f"Paused · {arrived}G goes back to live", style="yellow")
