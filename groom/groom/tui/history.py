from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from rich.text import Text

from groom.tui.clean import clean
from groom.tui.figures import NONE, cell, long_span, plural, signed, span, usd, usd_each, when
from groom.tui.found import why, worked_on
from groom.tui.link import Frame
from groom.tui.subject import Subject

EVERYTHING = 0
RANGES = ((30, "Last 30 days"), (7, "Last 7 days"), (EVERYTHING, "Everything, archives included"))
DAY_S = 86400
COMPARABLE_RUNS = 5
LOADING = "Reading the runs that ended…"
FAILED = "History could not be read\nThe Runs screen still works. Press R to retry."
NONE_ENDED = "No run has ended in the last 30 days."
NO_MATCH = "No runs match these filters. Press c to clear them."
COLUMNS = (
    "Run", "Repo", "Ending", "Ended", "Active", "Wall", "Cost", "Items", "$/item vs median", "Turns", "Gates", "Problems",
)
NARROW_COLUMNS = ("Run", "Ending", "Ended", "Active", "Cost")
MATCHED = "Matched"
WIDE = {"Run": 30, "Repo": 24, "Ending": 25, MATCHED: 44}
NARROW = {"Run": 26, "Ending": 17, MATCHED: 34}
ENDING_STYLE = {
    "success": "green", "gave_up": "yellow", "gave-up": "yellow", "interrupted": "yellow", "failed": "red", "crashed": "red",
}


@dataclass(frozen=True)
class HistoryFilters:
    text: str = ""
    workflow: str = ""
    repo: str = ""
    ending: str = ""
    days: int = 30

    @property
    def archives(self) -> bool:
        return self.days == EVERYTHING


@dataclass
class HistoryView:
    seen: float
    filters: HistoryFilters = field(default_factory=HistoryFilters)


def failed_since(runs: Sequence[Frame], seen: float) -> int:
    return sum(
        1
        for run in runs
        if (ended := run.get("ended"))
        and ended["failed"]
        and run.get("status") not in ("alive", "blocked")
        and ended["ended_ts"] > seen
    )


def badge_text(failed: int) -> Text:
    return Text(f"  History: {plural(failed, 'run', 'runs')} failed (H)", style="bold red") if failed else Text()


def ended_strip(ended: Frame, now: float) -> Text:
    how = clean(ended["ending_label"])
    if ended["ending"] != "success" and ended.get("node"):
        how += f" at {clean(ended['node'])}"
    lead = f"This run ended {span(now - ended['ended_ts'])} ago: {how}."
    return Text.assemble((lead, "bold red" if ended["failed"] else "bold"), "  It stays open here. Press H to open it in History.")


def repo_text(run: Frame) -> str:
    if not run.get("repo"):
        return ""
    return clean(run["repo"]) + (f"@{clean(run['branch'])}" if run.get("branch") else "")


def ended_subject(run: Frame) -> Subject:
    run_id = str(run["run_id"])
    label = run["ending_label"] if run["ready"] else "no ending recorded"
    ended_at = f"{when(run['ended_ts'])} · " if run.get("ended_ts") else ""
    detail = {
        "run_id": run_id,
        "indexed": bool(run.get("indexed")),
        "ended": {"ending": run["ending"] if run["ready"] else None, "ending_label": label, "ended_ts": run.get("ended_ts")},
        "head": {
            "handle": run_id,
            "state": "finished",
            "repo": repo_text(run),
            "status": "done",
            "status_label": "archived" if run.get("archived") else "ended",
            "activity": f"ended {ended_at}{label}",
        },
    }
    row = {"id": run_id, "run_id": run_id, "name": run["workflow"], "state": "finished"}
    return Subject(run_id, row, detail, archived=bool(run.get("archived")))


def own_text(run: Frame) -> str:
    return f"{run['run_id']} {repo_text(run)}"


def matched(run: Frame, filters: HistoryFilters) -> str:
    return why(run, own_text(run), filters.text)


def shown_runs(runs: Sequence[Frame], filters: HistoryFilters, now: float) -> list[Frame]:
    needle = filters.text.strip().lower()
    since = now - filters.days * DAY_S
    return [
        run
        for run in runs
        if filters.workflow in ("", run.get("workflow"))
        and filters.repo in ("", run.get("repo"))
        and filters.ending in ("", run.get("ending"))
        and (filters.archives or (run.get("ended_ts") or 0) >= since)
        and needle in f"{own_text(run)} {worked_on(run)}".lower()
    ]


def filters_holding(run: Frame, filters: HistoryFilters, now: float) -> HistoryFilters:
    if shown_runs([run], filters, now):
        return filters
    recent = HistoryFilters()
    return recent if shown_runs([run], recent, now) and not run.get("archived") else HistoryFilters(days=EVERYTHING)


def matches_out_of_range(runs: Sequence[Frame], older: Sequence[Frame], filters: HistoryFilters, now: float) -> int:
    if filters.archives or not filters.text.strip():
        return 0
    every = {str(run["run_id"]) for run in shown_runs([*runs, *older], replace(filters, days=EVERYTHING), now)}
    return len(every - {str(run["run_id"]) for run in shown_runs(runs, filters, now)})


def older_text(count: int) -> str:
    return f"{plural(count, 'older run matches', 'older runs match')}. Press a to show {'it' if count == 1 else 'them'}." if count else ""


def choices(runs: Sequence[Frame], endings: Sequence[Sequence[str]], name: str) -> list[tuple[str, str]]:
    if name == "range":
        return [(str(days), label) for days, label in RANGES]
    if name == "ending":
        return [("", "Any ending"), *((str(key), clean(label)) for key, label in endings)]
    values = sorted({str(run[name]) for run in runs if run.get(name)})
    return [("", f"All {name}s"), *((value, clean(value)) for value in values)]


def chosen(filters: HistoryFilters, name: str) -> str:
    return str(filters.days if name == "range" else getattr(filters, name))


def choose(filters: HistoryFilters, name: str, value: str) -> HistoryFilters:
    return replace(filters, days=int(value)) if name == "range" else replace(filters, **{name: value})


def scope_text(filters: HistoryFilters, endings: Sequence[Sequence[str]]) -> Text:
    ending = next((clean(label) for key, label in endings if key == filters.ending), clean(filters.ending))
    parts = (
        (clean(filters.workflow) or "All workflows", "w", filters.workflow),
        (clean(filters.repo) or "All repos", "p", filters.repo),
        (ending or "Any ending", "e", filters.ending),
        (dict(RANGES)[filters.days], "u", filters.days != RANGES[0][0]),
    )
    text = Text()
    for label, key, narrowed in parts:
        text.append(label, style="bold" if narrowed else "").append(f" ({key})  ", style="dim")
    if filters.text.strip():
        text.append(f"matching “{clean(filters.text.strip())}”", style="bold").append(" (/)", style="dim")
    return text


def _median(workflow: str, median: Frame | None) -> tuple[str, str]:
    count = int((median or {}).get("runs") or 0)
    who = f"median per {clean(workflow)} item"
    comparable = plural(count, "comparable run", "comparable runs")
    if median is not None and count >= COMPARABLE_RUNS:
        return usd_each(median["usd"]), f"{who}, {comparable}"
    return NONE, f"{who}: " + (f"only {comparable}" if count else "no comparable run yet") + ", and it takes 5"


def totals_text(runs: Sequence[Frame], filters: HistoryFilters, medians: Frame) -> Text:
    ready = [run for run in runs if run["ready"]]
    unreadable = sum(1 for run in runs if run.get("unreadable"))
    reading = len(runs) - len(ready) - unreadable
    estimate = sum(run.get("est_usd") or 0 for run in ready)
    partly = sum(1 for run in ready if run.get("cost_usd") is not None and run["priced_turns"] < run["turns"])
    notes = ["spent"]
    if estimate > 0:
        notes.append(f"{usd(estimate)} of it an estimate")
    if partly:
        notes.append(f"{plural(partly, 'run', 'runs')} partly priced")
    if reading:
        notes.append(f"{plural(reading, 'summary', 'summaries')} still being read")
    if unreadable:
        notes.append(f"{plural(unreadable, 'summary', 'summaries')} could not be read")
    cells = [
        (str(len(runs)), "run" if len(runs) == 1 else "runs"),
        (usd(sum(run.get("cost_usd") or 0 for run in ready) + estimate), ", ".join(notes)),
        (long_span(sum(run.get("active_s") or 0 for run in ready)), "active"),
    ]
    if ready:
        cells.append((f"{sum(run['ending'] == 'success' for run in ready)} of {len(ready)}", "ended in success"))
    if filters.workflow and runs:
        cells.append(_median(filters.workflow, medians.get(filters.workflow)))
    text = Text()
    for at, (big, label) in enumerate(cells):
        text.append("   " if at else "").append(big, style="bold").append(f" {label}", style="dim")
    return text


def _cost(run: Frame) -> Text:
    if run.get("cost_usd") is not None:
        text = Text(usd(run["cost_usd"]))
        if run["priced_turns"] < run["turns"]:
            text.append(f" {run['priced_turns']}/{run['turns']}", style="yellow")
        return text
    return Text(NONE if run.get("est_usd") is None else f"est {usd(run['est_usd'])}", style="dim")


def _each(run: Frame) -> Text:
    if run.get("per_item_usd") is None:
        estimate = run.get("per_item_est_usd")
        return Text(NONE if estimate is None else f"est {usd_each(estimate)}", style="dim")
    text = Text(usd_each(run["per_item_usd"]))
    if run.get("vs_pct") is not None:
        text.append(f" {signed(run['vs_pct'])}", style="yellow" if run["vs_pct"] > 0 else "green" if run["vs_pct"] < 0 else "dim")
    return text


def _items(run: Frame) -> Text:
    total = run.get("items_total")
    if total is None:
        return Text(NONE, style="dim")
    return Text(str(total) if run["items_done"] == total else f"{run['items_done']} of {total}")


def _ending(run: Frame) -> Text:
    if run["ready"]:
        return cell(run["ending_label"], ENDING_STYLE.get(str(run["ending"]), ""))
    if run.get("unreadable"):
        return Text("could not be read", style="red").append(" (R)", style="dim")
    return Text("reading its summary", style="dim")


def _count(value: int, style: str = "") -> Text:
    return Text(str(value), style=style if value else "dim")


def _fitted(text: Text, limit: int | None) -> Text:
    if limit is not None:
        text.truncate(limit, overflow="ellipsis")
    return text


def columns_for(shown: Sequence[Frame], filters: HistoryFilters, narrow: bool) -> tuple[str, ...]:
    columns = NARROW_COLUMNS if narrow else COLUMNS
    return (columns[0], MATCHED, *columns[1:]) if any(matched(run, filters) for run in shown) else columns


def run_cells(run: Frame, columns: Sequence[str], match: str = "") -> list[Text]:
    who = Text.assemble((clean(run["workflow"]), "bold"), f" {clean(run['run_id'])}")
    if run.get("archived"):
        who.append(" archived", style="dim")
    cells = {
        "Run": who,
        MATCHED: Text(match, style="cyan"),
        "Repo": Text(repo_text(run) or NONE),
        "Ending": _ending(run),
        "Ended": Text(when(run["ended_ts"]) if run.get("ended_ts") else NONE),
    }
    if run["ready"]:
        cells |= {
            "Active": Text(long_span(run["active_s"])),
            "Wall": Text(long_span(run["wall_s"]), style="dim"),
            "Cost": _cost(run),
            "Items": _items(run),
            "$/item vs median": _each(run),
            "Turns": _count(run["turns"]),
            "Gates": _count(run["gates"]),
            "Problems": _count(run["problems"], "yellow"),
        }
    limits = WIDE if "Repo" in columns else NARROW
    return [_fitted(cells.get(name, Text(NONE, style="dim")), limits.get(name)) for name in columns]
