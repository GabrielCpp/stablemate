from __future__ import annotations

from rich.table import Table
from rich.text import Text

from groom.tui.clean import clean
from groom.tui.figures import MEDIAN_WARN, NONE, cell, plural, signed, span, usd, usd_each
from groom.tui.link import Frame

STRIP_LEADS = {"step": "In step", "between": "Between turns", "node": "In node"}
QUIET = {"step": "no agent in a step", "between": "no turn running", "node": NONE}

Tile = tuple[str, str, Text]


def _cost(figures: Frame, as_of: float | None, ended: Frame | None, now: float) -> Tile:
    est = figures.get("est_usd")
    if not figures["reports_cost"]:
        who = ", ".join(clean(name) for name in figures.get("backends") or []) or "This backend"
        if ended:
            note = f"{who} reports no cost" if est is None else "estimate: this backend reports no cost"
            return "Cost", NONE if est is None else f"est {usd(est)}", Text(note, style="yellow")
        note = Text(f"{who} reports no cost", style="yellow")
        if est is not None:
            note.append(f" · est {usd(est)} at list price", style="dim")
        return "Cost", NONE, note
    priced = f"{figures['priced_turns']} of {figures['turns']} turns priced"
    if ended:
        partial = figures["priced_turns"] < figures["turns"]
        return "Cost", usd(figures["cost_usd"]), Text(priced, style="yellow" if partial else "dim")
    ago = f", {span(now - as_of)} ago" if as_of else ""
    note = f"as of the last finished turn{ago} · {priced}"
    if figures["active_s"] > 0:
        note += f" · {usd(figures['cost_usd'] / (figures['active_s'] / 3600))} per active hour"
    return "Cost so far", usd(figures["cost_usd"]), Text(note, style="dim")


def _why_not(compare: Frame) -> str:
    if compare["ending"] == "none":
        return "no ending recorded"
    if compare["ending"] == "success":
        return "an estimate has no median"
    return f"the run {clean(compare['ending_label'])}"


def each_note(compare: Frame) -> Text | None:
    if compare["per_item_usd"] is None:
        est = compare["per_item_est_usd"]
        if est is None:
            return None
        return Text(f"est {usd_each(est)} per item, not compared: {_why_not(compare)}", style="dim")
    each = f"{usd_each(compare['per_item_usd'])} per item"
    if compare["ending"] != "success":
        return Text(f"{each}, not compared: {_why_not(compare)}", style="dim")
    if compare["vs_pct"] is not None:
        note = Text(each + " ", style="dim")
        style = "yellow" if compare["vs_pct"] >= MEDIAN_WARN else ""
        return note.append(f"{signed(compare['vs_pct'])} vs median of {compare['vs_runs']} runs", style=style)
    kind = f"other comparable {clean(compare['workflow'])} run"
    others = plural(compare["vs_runs"], kind, kind + "s")
    if compare["vs_median_usd"] is not None:
        why = f"the median of {others} is {usd_each(compare['vs_median_usd'])}"
    else:
        why = (f"only {others}" if compare["vs_runs"] else f"no {kind} yet") + ", and it takes 5"
    return Text(f"{each}, no comparison: {why}", style="dim")


def _items(figures: Frame, ended: Frame | None, compare: Frame | None) -> Tile:
    total, done = figures.get("items_total"), figures.get("items_done") or 0
    if not total:
        return "Work items", NONE, Text("no item count reported", style="dim")
    value = f"{done} of {total}"
    compared = each_note(compare) if compare and done > 0 else None
    if compared is not None:
        return "Work items", value, compared
    stopped = bool(ended and ended.get("ending"))
    if not done:
        note = "no item finished, so no cost per item" if stopped else "none finished yet"
    elif figures["reports_cost"]:
        note = usd(figures["cost_usd"] / done) + (" per item" if stopped else " per finished item")
    elif figures.get("est_usd") is not None:
        note = f"est {usd(figures['est_usd'] / done)}" + (" per item" if stopped else " per finished item")
    else:
        note = "no cost per item without a price"
    return "Work items", value, Text(note, style="dim")


def _attention(data: Frame, running: Frame | None, now: float) -> Tile:
    if data.get("archive") == "gone":
        problems = plural(data["problems"], "problem", "problems")
        return "Attention", plural(data["gates"], "gate", "gates"), Text(problems, style="dim")
    standing = data["standing"]
    waiting = bool(running and running.get("wait_kind") == "operator")
    waited = standing["gate_wait_s"] + (max(0.0, now - running["since_ts"]) if running and waiting else 0)
    note = Text(f"{span(waited)} waiting · ", style="dim")
    problems = standing["problems"]
    note.append(plural(problems, "problem", "problems"), style="yellow" if problems else "")
    if problems:
        note.append("  (x to read them)")
    return "Attention", plural(standing["gates"] + waiting, "gate", "gates"), note


def tiles(data: Frame, running: Frame | None, ended: Frame | None, now: float) -> list[Tile]:
    figures = data["figures"]
    wall = f"{span(figures['wall_s'])} wall"
    if data.get("archive") != "gone":
        sessions = plural(figures["sessions"], "session", "sessions")
        wall += f", {sessions}, {plural(figures['conversations'], 'conversation', 'conversations')}"
    retries = plural(data["standing"]["retries"], "backend retry", "backend retries")
    return [
        _cost(figures, data.get("as_of_ts"), ended, now),
        ("Active time", span(figures["active_s"]), Text(wall, style="dim")),
        _items(figures, ended, data.get("compare")),
        ("Agent turns", str(figures["turns"]), Text(retries, style="dim")),
        _attention(data, running, now),
    ]


def tiles_table(shown: list[Tile]) -> Table:
    table = Table.grid(padding=(0, 2))
    table.add_column(style="dim", no_wrap=True)
    table.add_column(style="bold", no_wrap=True, justify="right")
    table.add_column()
    for label, value, note in shown:
        table.add_row(label, value, note)
    return table


def _norm(strip: Frame, lasted: float) -> Text:
    if strip["kind"] == "wait":
        return Text("no norm while waiting", style="dim")
    norm = strip.get("norm")
    if not norm:
        return Text("reading the norm", style="dim")
    if strip["kind"] == "node":
        return Text("no finished visit to compare yet", style="dim")
    if norm["median_s"] is None:
        return Text(f"no norm yet: {plural(norm['runs'], 'comparable run', 'comparable runs')}", style="dim")
    usual = ("this step" if strip["kind"] == "step" else "a turn here") + f" usually takes {span(norm['median_s'])}"
    if lasted > norm["median_s"] and strip["kind"] != "between":
        return Text(f"longer than usual: {usual}", style="yellow")
    return Text(usual, style="dim")


def _lead(strip: Frame) -> str:
    if strip["kind"] != "wait":
        return STRIP_LEADS.get(strip["kind"], "In turn")
    return "Waiting on you" if strip["wait_kind"] == "operator" else f"Waiting on {clean(strip['wait_kind'])}"


def strip_table(strip: Frame, now: float) -> Table:
    table = Table.grid(padding=(0, 2))
    table.add_column(style="dim", no_wrap=True)
    table.add_column()
    table.add_row("Node", cell(strip["node"], "bold"))
    if strip["kind"] != "node":
        table.add_row("In node", span(now - strip["node_since_ts"]))
    lasted = now - strip["started_ts"]
    table.add_row(_lead(strip), Text(span(lasted) + "  ").append_text(_norm(strip, lasted)))
    idle = strip["idle_since_ts"]
    table.add_row("Agent idle", QUIET.get(strip["kind"], "") if idle is None else span(now - idle))
    table.add_row("Last beat", f"{span(now - strip['beat_ts'])} ago" if strip["beat_ts"] else NONE)
    return table
