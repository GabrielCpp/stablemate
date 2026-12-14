from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

from groom.tui.link import Frame

NO_ITEM = "-"
TURNS = ("turn", "running")
QUIET = ("doing", "log")


ITEMS_PAGE = 20


@dataclass(frozen=True)
class Filters:
    query: str = ""
    problems: bool = False
    item: str = ""
    steps: bool = False
    logs: bool = False

    @property
    def whole(self) -> bool:
        return bool(self.problems or self.needle or self.item)

    @property
    def needle(self) -> str:
        return " ".join(self.query.lower().split())

    def query_from(self, skip: int | None) -> dict[str, str]:
        window = {"items": str(ITEMS_PAGE)} if skip is None else {"skip": str(skip)}
        return ({} if self.whole else window) | ({"logs": "1"} if self.logs else {})


@dataclass(frozen=True)
class Line:
    key: str
    kind: str
    data: Frame
    depth: int = 0
    open: bool = False
    problem: bool = False
    hit: str = ""
    state: str = ""

    @property
    def readable(self) -> bool:
        return self.kind == "turn" or (self.kind == "entry" and self.data["kind"] != "doing")

    @property
    def live(self) -> bool:
        return self.state == "running" or bool(self.data.get("open"))


@dataclass(frozen=True)
class Timeline:
    rows: dict[str, Frame] = field(default_factory=dict)
    items: tuple[Frame, ...] = ()
    problems: int = 0
    logs: int = 0
    steps: int = 0
    older: int = 0
    running: bool = False

    def work_ids(self) -> list[str]:
        return [str(item["work_id"]) for item in reversed(self.items) if item["work_id"]]

    def entries(self) -> Iterator[tuple[Frame, Frame, Frame]]:
        for item in self.items:
            for part in item["passes"]:
                for entry in part["entries"]:
                    yield item, part, entry

    def keys(self, problems: bool = False) -> set[str]:
        found: set[str] = set()
        for _, _, entry in self.entries():
            if problems:
                found |= {entry["key"]} if entry.get("problem") else set()
            elif entry["kind"] == "steps":
                found |= {step["key"] for step in entry["steps"]}
            elif entry["kind"] != "doing" and not failed_turn(entry):
                found.add(entry["key"])
        return found

    def newest(self, problems: bool = False) -> str:
        moments: list[tuple[float, str]] = []
        steps: list[tuple[float, str]] = []
        for _, _, entry in self.entries():
            if problems:
                if entry.get("problem"):
                    moments.append((entry["ts"], entry["key"]))
            elif entry["kind"] == "steps":
                steps += [(step["ts"], step["key"]) for step in entry["steps"]]
            elif entry["kind"] not in QUIET and not failed_turn(entry):
                moments.append((entry["ts"], entry["key"]))
        return max(moments or steps, default=(0.0, ""))[1]

    def holds(self, key: str) -> bool:
        return bool(key) and bool(self.folds_of(key) or key in self.rows)

    def folds_of(self, key: str) -> dict[str, bool]:
        for item, part, entry in self.entries():
            folds = {item_key(item): True, pass_key(item, part): True}
            if entry["key"] == key:
                return folds
            if entry["kind"] == "steps" and any(step["key"] == key for step in entry["steps"]):
                return {**folds, entry["key"]: True}
        return {}

    def turn_of(self, key: str) -> str:
        return next((str(one["turn"]) for _, _, one in self.entries() if one["key"] == key and failed_turn(one)), "")

    def failure_of(self, slug: str) -> str:
        return next((str(one["key"]) for _, _, one in self.entries() if failed_turn(one) and one["turn"] == slug), "")


@dataclass
class Follow:
    on: bool = False
    aimed: str = ""
    held: set[str] = field(default_factory=set)

    def moved(self, at: str, newest: str, keys: set[str]) -> None:
        if self.on and at and at != self.aimed:
            self.on = False
            self.aimed = ""
            self.held = keys
        elif not self.on and at and at == newest:
            self.on = True
            self.aimed = at

    def arrived(self, keys: set[str]) -> int:
        return 0 if self.on else len(keys - self.held)


def read_timeline(body: Frame, running: bool) -> Timeline:
    rows = {}
    for row in body["rows"]:
        lost = row["status"] == "running" and not running
        rows[str(row["slug"])] = {**row, "status": "unrecorded"} if lost else row
    return Timeline(
        rows, tuple(body.get("items") or ()), int(body.get("problems") or 0), int(body.get("log_count") or 0),
        int(body.get("step_count") or 0), int(body.get("older") or 0), running,
    )


def failed_turn(entry: Frame) -> bool:
    return entry["kind"] == "failed" and bool(entry.get("turn"))


def item_key(item: Frame) -> str:
    return f"item:{item['work_id']}"


def pass_key(item: Frame, part: Frame) -> str:
    return f"pass:{item['work_id']}|{part['flow']}|{part['pass']}"


def item_state(item: Frame, running: bool) -> str:
    if running and (item["running"] or item["latest"]):
        return "running" if item["running"] else "in progress"
    return {"done": "done", "uncounted": "not counted"}.get(str(item["outcome"]), "count unknown")


def _matches(text: str, needle: str) -> bool:
    return not needle or needle in text.lower()


def _kept(entry: Frame, timeline: Timeline, filters: Filters, hits: Mapping[str, str]) -> list[Frame]:
    needle, kind = filters.needle, entry["kind"]
    if filters.problems and not entry.get("problem"):
        return []
    if not filters.problems and failed_turn(entry):
        return []
    if not needle:
        return [entry]
    if kind == "steps":
        return [step for step in entry["steps"] if _matches(f"{step['name']} {step['result']}", needle)]
    if kind == "doing":
        return []
    if kind in TURNS:
        row = timeline.rows.get(entry["key"])
        found = row is not None and (entry["key"] in hits or _matches(f"{row['node']} {row['result']}", needle))
        return [entry] if found else []
    return [entry] if _matches(f"{entry.get('name') or ''} {entry.get('result') or ''}", needle) else []


def _entry_lines(
    entry: Frame, timeline: Timeline, filters: Filters, hits: Mapping[str, str], folds: Mapping[str, bool], depth: int
) -> Iterator[Line]:
    key = str(entry["key"])
    if entry["kind"] == "steps":
        shown = folds.get(key, filters.steps)
        yield Line(key, "fold", entry, depth, shown)
        if shown:
            yield from (Line(str(step["key"]), "entry", step, depth + 1) for step in entry["steps"])
    elif entry["kind"] in TURNS:
        row = timeline.rows.get(key)
        if row is not None:
            broke = row["status"] == "failed" or bool(timeline.failure_of(key))
            hit = hits.get(key, "") if not _matches(str(row["result"]), filters.needle) else ""
            yield Line(key, "turn", row, depth, problem=broke, hit=hit, state=str(row["status"]))
    else:
        yield Line(key, "entry", entry, depth, problem=bool(entry.get("problem")))


def lines(timeline: Timeline, filters: Filters, hits: Mapping[str, str], folds: Mapping[str, bool]) -> list[Line]:
    forced = filters.problems or bool(filters.needle)
    headed = len(timeline.items) != 1 or bool(timeline.items[0]["work_id"])
    out: list[Line] = []
    if timeline.older and not filters.whole:
        out.append(Line("older", "older", {"older": timeline.older}))
    for item in timeline.items:
        if filters.item and (item["work_id"] or NO_ITEM) != filters.item:
            continue
        passes = []
        for part in item["passes"]:
            kept = [one for entry in part["entries"] for one in _kept(entry, timeline, filters, hits)]
            if kept or not forced:
                passes.append((part, kept))
        if not passes:
            continue
        state = item_state(item, timeline.running)
        item_open = forced or not headed or folds.get(item_key(item), state in ("running", "in progress"))
        if headed:
            out.append(Line(item_key(item), "item", item, 0, item_open, state=state))
        if not item_open:
            continue
        for part, kept in passes:
            pass_open = forced or folds.get(pass_key(item, part), part["state"] in ("running", "open"))
            out.append(Line(pass_key(item, part), "pass", part, int(headed), pass_open, state=str(part["state"])))
            if pass_open:
                for entry in kept:
                    out += _entry_lines(entry, timeline, filters, hits, folds, int(headed) + 1)
    return out


def newest_shown(timeline: Timeline, shown: list[Line], problems: bool) -> str:
    readable = [line.key for line in shown if line.readable]
    newest = timeline.newest(problems)
    return newest if newest in readable else (readable or [""])[-1]


def next_problem(shown: list[Line], at: int) -> int:
    order = [*range(at + 1, len(shown)), *range(0, min(at + 1, len(shown)))]
    return next((index for index in order if shown[index].readable and shown[index].problem), -1)
