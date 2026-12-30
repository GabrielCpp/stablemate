from __future__ import annotations

from rich.console import Group, RenderableType
from rich.table import Table
from rich.text import Text

from groom.tui.clean import clean
from groom.tui.figures import NONE, cell, percent, span, tokens, usd, when
from groom.tui.link import Frame
from groom.tui.subject import Subject

CLOCK_SEGMENTS = (
    ("agent", "Agent turns", "green"),
    ("deterministic", "Deterministic", "cyan"),
    ("infra", "Infra", "blue"),
    ("wait", "Waits", "yellow"),
    ("unclassified", "Unclassified", "magenta"),
    ("resume_gap", "Stopped between sessions", "bright_black"),
)
BAR_WIDTH = 60
ENDINGS = {
    "terminal": "finished", "ended": "finished", "interrupted": "interrupted",
    "reload": "reloaded", "fail": "failed", "aborted": "crashed",
}
NO_RUN_ID = "No figures for this run\nIt has not reported a telemetry run id."
NOTHING_YET = "No finished work yet\nFigures appear when the first node finishes."
GONE = (
    "This archive's files are gone\nThe cost and times below come from the run's stored summary. "
    "Activity and transcripts cannot be read."
)
RETRY = "  Press R to retry."


def reading_text(subject: Subject) -> str:
    if subject.archived:
        if subject.detail.get("indexed"):
            return "Reading the archive…"
        return "Reading the archive for the first time. This takes a few seconds once, then it is instant."
    return "Reading this run…" if subject.ended else "Reading this run's figures…"


def failed_text(subject: Subject) -> str:
    if subject.archived:
        return "This archive could not be read\nIts row in the list comes from the stored summary." + RETRY
    if subject.ended:
        return "This run's figures could not be read\nThe list still works." + RETRY
    return "These figures could not be read\nThe Activity tab still works." + RETRY


def said(text: str, style: str = "yellow") -> Text:
    head, _, rest = text.partition("\n")
    return Text.assemble((head, f"bold {style}".strip()), "\n" if rest else "", rest)


def section(title: str, aside: str = "") -> Text:
    return Text.assemble((f"\n{title}", "bold"), (f"  {aside}" if aside else "", "dim"))


def ending_banner(ending: Frame | None) -> Text | None:
    if not ending:
        return None
    style = "yellow" if ending.get("ending") == "gave-up" else "red"
    text = Text.assemble((clean(ending["head"]), f"bold {style}"), "\n", clean(ending.get("text")))
    if ending.get("moment"):
        text.append("  (m opens this moment in Activity)", style="dim")
    if ending.get("command"):
        where = "run this inside the container it ran in" if ending.get("container") else "run this in a terminal"
        text.append(f"\nTo continue it, {where}: ", style="dim")
        text.append(clean(ending["command"]))
    elif ending.get("gone"):
        text.append("\nThis run's folder is gone, so it cannot be continued.", style="dim")
    elif ending.get("unrecorded"):
        text.append("\nThis run recorded no launch command, so it cannot be continued from here.", style="dim")
    return text


def wall_clock(clock: Frame) -> Group:
    wall = clock["wall"]
    bar = Text(no_wrap=True)
    legend = Table.grid(padding=(0, 2))
    for key, label, style in CLOCK_SEGMENTS:
        seconds = clock[key]
        bar.append("█" * (round(seconds / wall * BAR_WIDTH) if wall > 0 else 0), style=style)
        legend.add_row(Text("■", style=style), label, span(seconds), Text(percent(seconds, wall), style="dim"))
    return Group(section("Where the wall clock went", f"{span(wall)} from first span to last span"), bar, legend)


def _grid(*names: str) -> Table:
    table = Table(box=None, padding=(0, 2, 0, 0), header_style="dim", show_edge=False)
    for name in names:
        table.add_column(name)
    return table


def _model_cost(row: Frame) -> str:
    if row["cost_usd"] is None:
        est = row.get("est_cost_usd")
        return f"est {usd(est)}" if est is not None else "not reported"
    partial = f" ({row['cost_turns']} of {row['turns']} priced)" if row["cost_turns"] < row["turns"] else ""
    return usd(row["cost_usd"]) + partial


def models(rows: list[Frame]) -> Group:
    table = _grid("Model", "Turns", "Cost", "Output", "Cache read")
    for row in rows:
        share = row["cache_read_share"]
        cached = NONE if share is None else f"{round(share * 100)}% ({tokens(row['cache_read_tokens'])})"
        table.add_row(cell(row["model"]), str(row["turns"]), _model_cost(row), tokens(row["output_tokens"]), cached)
    return Group(section("Models"), table)


def _gas(detail: Frame) -> object:
    cells = (detail.get("metrics") or {}).get("cells") or []
    return next((one["value"] for one in cells if one["key"] == "gas"), "")


def facts(data: Frame, subject: Subject) -> Group:
    held, head, ended = data["facts"], subject.detail.get("head") or {}, subject.ended
    ending = data.get("ending") or {}
    rows: list[tuple[str, object]] = []
    if ended:
        rows.append(("Ending", ending.get("fact") or ended.get("ending_label")))
    rows.append(("Started", when(held["started_ts"]) if held.get("started_ts") else ""))
    if ended and ended.get("ended_ts"):
        rows.append(("Ended" if ended.get("ending") else "Last record", when(ended["ended_ts"])))
    rows += [
        ("Branch", held.get("branch")), ("Run id", subject.run_id), ("pid", head.get("pid")),
        ("Gas", _gas(subject.detail)), ("Run directory", held.get("run_dir")), ("Checkout", head.get("checkout")),
    ]
    table = Table.grid(padding=(0, 2))
    table.add_column(style="dim", no_wrap=True)
    table.add_column(overflow="fold")
    for label, value in rows:
        if value:
            table.add_row(label, cell(value))
    return Group(section("Run"), table)


def _how_it_stopped(row: Frame, last: bool, live: bool) -> str:
    ended = row.get("ended")
    if not ended:
        return "running" if last and live else "no recorded ending"
    word = ENDINGS.get(ended["terminal"], clean(ended["terminal"]))
    why = ended.get("cause_words")
    if not why and ended.get("error_kind") != "interrupt":
        why = ended.get("message") or ended.get("error_class")
    return f"{word}: {clean(why)}" if why else word


def sessions(rows: list[Frame], live: bool) -> Group:
    table = _grid("Session", "Started", "Active", "Stopped for", "How it stopped")
    for at, row in enumerate(rows):
        last = at == len(rows) - 1
        if row["gap_s"] is not None:
            gap = span(row["gap_s"])
        else:
            gap = "still running" if last and live and not row.get("ended") else NONE
        table.add_row(str(at + 1), when(row["start_ts"]), span(row["active_s"]), gap, _how_it_stopped(row, last, live))
    return Group(section("Sessions", "why the run stopped between them"), table)


def lower_half(data: Frame, subject: Subject) -> RenderableType:
    if data.get("archive") == "gone" or not data.get("finished"):
        return facts(data, subject)
    return Group(models(data["models"]), facts(data, subject), sessions(data["sessions"], subject.alive))

