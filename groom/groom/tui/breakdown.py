from __future__ import annotations

from dataclasses import dataclass, replace

from rich.text import Text

from groom.tui.clean import clean
from groom.tui.figures import MEDIAN_WARN, NONE, percent, plural, signed, span, tokens, usd
from groom.tui.link import Frame

VIEWS = (("flow", "By flow"), ("node", "By node"), ("item", "By work item"))
SORTS = (("time", "Time"), ("cost", "Cost"))
CELL_WIDTH = 9
ITEM_SHARE_NOTE = "a step's share is of its item"
OLDER_SERVER_NOTE = "restart groom serve to see each item's steps"


@dataclass(frozen=True)
class Row:
    key: str
    name: str
    cells: tuple[str, ...]
    depth: int = 0
    opened: bool | None = None
    current: bool = False
    warn: int = -1
    own_line: bool = False


def offered_views(data: Frame) -> tuple[tuple[str, str], ...]:
    return VIEWS if data.get("items") else VIEWS[:2]


def next_view(data: Frame, view: str) -> str:
    names = [name for name, _ in offered_views(data)]
    return names[(names.index(view) + 1) % len(names)] if view in names else names[0]


def shown_view(data: Frame, view: str) -> str:
    return view if view in [name for name, _ in offered_views(data)] else "flow"


def _shows_estimate(data: Frame) -> bool:
    return not data["cost"]["reports_cost"] and data["cost"].get("est_usd") is not None


def headings(data: Frame, view: str, finished: bool) -> tuple[str, ...]:
    money = "Cost" if data["cost"]["reports_cost"] or _shows_estimate(data) else "Output"
    if view == "node":
        runs = data.get("norm_runs") or 0
        median = f"vs med {runs}" if runs >= 5 else "vs med"
        return ("Node", "Kind", "Visits", "Time", "Mean", median, "Longest", money, "Cost %", "Retries")
    if view == "item":
        return ("Work item › flow › state › node", "Passes", "Time", "Time %", money, "Cost %", "Retries", "Outcome")
    if not finished:
        return ("Flow › state › node", "Visits", "Time")
    return ("Flow › state › node", "Visits", "Time", "Time %", money, "Cost %", "Retries")


def median_note(data: Frame) -> str:
    runs = data.get("norm_runs") or 0
    if runs >= 5:
        return f"vs med compares the mean with the median of {runs} runs."
    return f"vs med is empty: {plural(runs, 'run', 'runs')}, under five."


def item_note(data: Frame) -> str:
    return ITEM_SHARE_NOTE if "flows" in data["items"]["outside"] else OLDER_SERVER_NOTE


def _ranked(rows: list[Frame], data: Frame, sort: str) -> list[Frame]:
    money = "cost_usd" if data["cost"]["reports_cost"] else ("est_cost_usd" if _shows_estimate(data) else "output_tokens")

    def rank(row: Frame) -> float:
        value = row.get(money if sort == "cost" else "time_s")
        return -1 if value is None else value

    return sorted(rows, key=rank, reverse=True)


def _money(row: Frame, data: Frame) -> str:
    if _shows_estimate(data):
        est = row.get("est_cost_usd")
        return NONE if est is None else f"est {usd(est)}"
    if not data["cost"]["reports_cost"]:
        return tokens(row["output_tokens"])
    return NONE if row["cost_usd"] is None else usd(row["cost_usd"])


def _share(row: Frame, data: Frame) -> str:
    if _shows_estimate(data):
        est = row.get("est_cost_usd")
        return NONE if est is None else percent(est, data["cost"]["est_usd"])
    if not data["cost"]["reports_cost"] or row["cost_usd"] is None:
        return NONE
    return percent(row["cost_usd"], data["cost"]["usd"])


def _holds(row: Frame, depth: int, running: Frame | None) -> bool:
    if not running or not (running.get("flow") or running.get("state")):
        return False
    if depth == 0:
        if running.get("flow"):
            return row["kind"] == "flow" and row["name"] == running["flow"]
        return row["kind"] == "workflow"
    return depth == 1 and row["kind"] == "state" and bool(row["children"]) and row["name"] == running.get("state")


def _running_row(running: Frame, depth: int, before: int, after: int, now: float) -> Row:
    path = [running.get("flow") if depth < 1 else "", running.get("state") if depth < 2 else "", running.get("node")]
    name = " › ".join(clean(part) for part in path if part)
    kind = running.get("wait_kind")
    lead = f"waiting on {'the operator' if kind == 'operator' else clean(kind)}" if kind else "running"
    since = running.get("since_ts")
    lasted = span(running["wait_elapsed_s" if kind else "elapsed_s"] if since is None else now - since)
    return Row("running", f"{name}  {lead}", (NONE,) * before + (lasted,) + (NONE,) * after, depth, current=True)


def _flow_rows(
    rows: list[Frame], data: Frame, sort: str, running: Frame | None, flipped: frozenset[str], now: float,
    depth: int = 0, path: str = "",
) -> list[Row]:
    found: list[Row] = []
    for row in _ranked(rows, data, sort):
        key = f"{path}/{row['kind']}:{row['name']}:{row.get('title') or ''}"
        holds = _holds(row, depth, running)
        folds = bool(row["children"]) or holds
        opened = (key in flipped) != (depth == 0 or holds)
        name = clean(row["name"]) + (" (no span recorded)" if row.get("title") else "")
        visits = NONE if row["visits"] is None else str(row["visits"])
        cells = (
            visits, span(row["time_s"]), percent(row["time_s"], data["time_s"]),
            _money(row, data), _share(row, data), str(row["retries"]),
        )
        found.append(Row(key, name, cells, depth, opened if folds else None))
        if not (folds and opened):
            continue
        inner = running if holds else None
        if inner and not any(_holds(child, depth + 1, inner) for child in row["children"]):
            found.append(_running_row(inner, depth + 1, 1, 4, now))
        found += _flow_rows(row["children"], data, sort, inner, flipped, now, depth + 1, key)
    return found


def _median(row: Frame) -> tuple[str, bool]:
    norm = row.get("norm")
    if not norm or norm["median_s"] is None or not row["samples"]:
        return NONE, False
    change = (row["time_s"] / row["samples"] - norm["median_s"]) / norm["median_s"] * 100
    return signed(change), change >= MEDIAN_WARN


def _node_rows(data: Frame, sort: str) -> list[Row]:
    found = []
    for row in _ranked(data["nodes"], data, sort):
        median, longer = _median(row)
        mean = span(row["time_s"] / row["samples"]) if row["samples"] else NONE
        cells = (
            clean(row["kind"])[:CELL_WIDTH - 1], str(row["visits"]), span(row["time_s"]), mean, median,
            span(row["longest_s"]), _money(row, data), _share(row, data), str(row["retries"]),
        )
        found.append(Row(f"node:{row['node']}", clean(row["node"]), cells, warn=4 if longer else -1))
    return found


def _outcome(row: Frame, opened: bool) -> str:
    if opened:
        return "open"
    return {"done": "done", "uncounted": "uncounted"}.get(row["outcome"], NONE)


def _item_line(key: str, name: str, passes: str, time_s: float, row: Frame, data: Frame, outcome: str) -> Row:
    steps = row.get("flows")
    cells = (
        passes, span(time_s), percent(time_s, data["items"]["total"]["time_s"]), _money(row, data), _share(row, data),
        NONE if steps is None else str(sum(step["retries"] for step in steps)), outcome,
    )
    return Row(key, name, cells, own_line=True)


def _step_rows(key: str, time_s: float, row: Frame, data: Frame, flipped: frozenset[str], now: float) -> list[Row]:
    own = {**data, "time_s": time_s, "cost": {**data["cost"], "usd": row["cost_usd"], "est_usd": row.get("est_cost_usd")}}
    steps = _flow_rows(row["flows"], own, "time", None, flipped, now, 1, key)
    return [replace(step, cells=(*step.cells, NONE)) for step in steps]


def _item_rows(data: Frame, running: Frame | None, flipped: frozenset[str], now: float) -> list[Row]:
    items = data["items"]
    rows, outside, total = items["rows"], items["outside"], items["total"]
    latest = max(rows, key=lambda row: row["last_ts"], default=None) if running else None
    parts = [
        (f"item:{row['work_id']}", clean(row["work_id"]), str(row["passes"]), row["seconds"], row, _outcome(row, row is latest))
        for row in rows
    ]
    parts.append(("outside", "outside any work item", NONE, outside["time_s"], outside, NONE))
    found: list[Row] = []
    for key, name, passes, time_s, row, outcome in parts:
        opened = key in flipped
        line = _item_line(key, name, passes, time_s, row, data, outcome)
        found.append(replace(line, opened=opened if row.get("flows") else None, current=row is latest))
        if opened and row.get("flows"):
            found += _step_rows(key, time_s, row, data, flipped, now)
    found.append(_item_line("total", "Total", NONE, total["time_s"], {**total, "flows": data["flows"]}, data, NONE))
    return found


def breakdown_rows(
    data: Frame, running: Frame | None, view: str, sort: str, flipped: frozenset[str], finished: bool, now: float
) -> list[Row]:
    if not finished:
        return [_running_row(running, 0, 1, 0, now)] if running else []
    if view == "node":
        return ([_running_row(running, 0, 2, 6, now)] if running else []) + _node_rows(data, sort)
    if view == "item":
        return _item_rows(data, running, flipped, now)
    loose = running and not any(_holds(row, 0, running) for row in data["flows"])
    head = [_running_row(running, 0, 1, 4, now)] if running and loose else []
    return head + _flow_rows(data["flows"], data, sort, running, flipped, now)


def _cell(value: str) -> str:
    return f" {value:>{CELL_WIDTH - 1}}"


def _room(cells: tuple[str, ...], width: int) -> int:
    return max(12, width - sum(len(_cell(value)) for value in cells))


def _fitted(name: str, cells: tuple[str, ...], width: int) -> Text:
    room = _room(cells, width)
    text = Text(name, no_wrap=True, overflow="ellipsis")
    text.truncate(room, overflow="ellipsis", pad=True)
    for value in cells:
        text.append(_cell(value))
    return text


def row_line(row: Row, width: int) -> Text:
    mark = "" if row.opened is None else ("▾ " if row.opened else "▸ ")
    name = "  " * row.depth + (mark or "  ") + row.name
    if row.own_line and len(name) > _room(row.cells, width):
        text = Text(name + "\n", no_wrap=True, overflow="ellipsis").append_text(_fitted("", row.cells, width))
    else:
        text = _fitted(name, row.cells, width)
    if row.current:
        text.stylize("green")
    if row.warn >= 0:
        end = len(text) - CELL_WIDTH * (len(row.cells) - row.warn - 1)
        text.stylize("yellow", end - CELL_WIDTH, end)
    return text


def heading_line(names: tuple[str, ...], width: int) -> Text:
    text = _fitted("  " + names[0], names[1:], width)
    text.stylize("dim")
    return text
