"""The run labels table: what each run worked on, as its workflow declared it, and where the work landed."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import PurePath
from typing import Any

from groom.store import STORE, read_connection, reading, register_table, resilient

MARK = "workhorse.label."
RAN, MOVED, OWN = 0, 1, 2

_DDL = """
CREATE TABLE IF NOT EXISTS run_labels (
    key        TEXT NOT NULL,
    value      TEXT NOT NULL,
    workflow   TEXT NOT NULL,
    run_id     TEXT NOT NULL,
    run_dir    TEXT NOT NULL,
    repository TEXT NOT NULL,
    branch     TEXT NOT NULL,
    standing   INTEGER NOT NULL,
    first_seen REAL NOT NULL,
    last_seen  REAL NOT NULL,
    PRIMARY KEY (run_id, run_dir, workflow, key, value, repository, branch)
) WITHOUT ROWID;
"""

register_table("run_labels", _DDL, ())

_UPSERT = """
INSERT INTO run_labels
    (key, value, workflow, run_id, run_dir, repository, branch, standing, first_seen, last_seen)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT DO UPDATE SET
    standing = max(standing, excluded.standing),
    first_seen = min(first_seen, excluded.first_seen),
    last_seen = max(last_seen, excluded.last_seen)
"""

type Row = tuple[str, str, str, str, str, str, str, int, float, float]


@dataclass(frozen=True, slots=True)
class Place:
    """A repository and branch a run touched: its own branch, one that also moved, or only the checkout it ran in."""

    repository: str
    branch: str
    standing: int

    @property
    def text(self) -> str:
        return f"{self.repository}@{self.branch}" if self.branch else self.repository


@dataclass(frozen=True, slots=True)
class Match:
    """One run a search found, with the label that matched and the places that label's work landed."""

    key: str
    value: str
    exact: bool
    workflow: str
    run_id: str
    run_dir: str
    places: tuple[Place, ...]
    first_seen: float
    last_seen: float


def _snapshot(attrs: Mapping[str, Any], phase: str) -> dict[str, dict[str, Any]]:
    """The checkouts a step saw at one of its ends, by path."""
    try:
        found = json.loads(attrs.get(f"workhorse.repositories.{phase}") or "[]")
    except (TypeError, ValueError):
        return {}
    if not isinstance(found, list):
        return {}
    return {str(one["path"]): one for one in found if isinstance(one, dict) and one.get("path")}


def _repository(origin: str, path: str, branch: str) -> str:
    """The repository's name from its origin, else from its folder without the branch a worktree folder ends in."""
    if origin:
        return PurePath(origin.rstrip("/").replace(":", "/")).name.removesuffix(".git")
    return PurePath(path).name.removesuffix(_worktree_suffix(branch))


def _worktree_suffix(branch: str) -> str:
    return "-" + branch.replace("/", "-") if branch else ""


def _place(checkout: Mapping[str, Any], moved: bool) -> Place:
    path = str(checkout.get("path") or "")
    branch = str(checkout.get("branch") or "")
    suffix = _worktree_suffix(branch)
    own = bool(suffix) and PurePath(path).name.endswith(suffix)
    standing = RAN if not moved else OWN if own else MOVED
    return Place(_repository(str(checkout.get("origin") or ""), path, branch), branch, standing)


def places_of(span: Mapping[str, Any]) -> list[Place]:
    """Where one step's commits landed, or the checkout it ran in when nothing moved."""
    attrs = span.get("attrs") or {}
    before, after = _snapshot(attrs, "start"), _snapshot(attrs, "end")
    moved = [
        _place(checkout, moved=True)
        for path, checkout in after.items()
        if path in before and checkout.get("head") != before[path].get("head")
    ]
    if moved:
        return moved
    held = next((one for one in (after or before).values() if one.get("role") == "cwd"), None)
    if held is not None:
        return [_place(held, moved=False)]
    path = str(attrs.get("workspace.path.start") or "")
    branch = str(span.get("branch") or attrs.get("git.branch.start") or "")
    origin = str(attrs.get("git.origin.start") or "")
    return [Place(str(span.get("repo") or "") or _repository(origin, path, branch), branch, RAN)]


def rows_of(spans: Iterable[Mapping[str, Any]]) -> list[Row]:
    """The table rows a batch of steps states. A step with no label still says where its run worked."""
    found: dict[tuple[str, str, str, str, str, str, str], tuple[int, float, float]] = {}
    for span in spans:
        run_id = str(span.get("run_id") or "")
        if not run_id:
            continue
        attrs = span.get("attrs") or {}
        labels = [(name.removeprefix(MARK), str(value)) for name, value in attrs.items() if name.startswith(MARK) and value != ""]
        start, end = float(span["start_ts"]), float(span["end_ts"])
        run = (str(span.get("workflow") or ""), run_id, str(span.get("run_dir") or ""))
        for place in places_of(span):
            for key, value in labels or [("", "")]:
                at = (key, value, *run, place.repository, place.branch)
                standing, first, last = found.get(at, (place.standing, start, end))
                found[at] = (max(standing, place.standing), min(first, start), max(last, end))
    return [(*at, *seen) for at, seen in found.items()]


@resilient
def record(spans: list[dict[str, Any]]) -> None:
    """Index what a batch of finished steps says its runs worked on."""
    rows = rows_of(spans)
    if rows:
        with STORE.writing() as conn:
            conn.executemany(_UPSERT, rows)


@resilient
def forget(run_ids: list[str]) -> int:
    """Drop every label of these runs, for the purge that deletes the runs themselves."""
    with STORE.writing() as conn:
        return sum(conn.execute("DELETE FROM run_labels WHERE run_id = ?", (run_id,)).rowcount for run_id in run_ids)


def _best_places(rows: Iterable[sqlite3.Row]) -> tuple[Place, ...]:
    """The places a run's rows name, its own branches first. The checkout it ran in counts only when nothing moved."""
    best: dict[tuple[str, str], int] = {}
    for row in rows:
        at = (row["repository"], row["branch"])
        best[at] = max(best.get(at, RAN), row["standing"])
    ranked = sorted((Place(*at, standing) for at, standing in best.items() if any(at)), key=lambda one: -one.standing)
    landed = [one for one in ranked if one.standing > RAN]
    return tuple(landed or ranked)


@reading
def by_run(run_ids: Iterable[str]) -> dict[str, dict[str, Any]]:
    """Each run's labels, latest first, and the places it worked, as the list rows carry them."""
    grouped: dict[str, list[sqlite3.Row]] = {run_id: [] for run_id in run_ids}
    conn = read_connection()
    if len(grouped) == 1:
        rows = conn.execute("SELECT * FROM run_labels WHERE run_id = ? ORDER BY last_seen DESC", tuple(grouped))
    else:
        rows = conn.execute("SELECT * FROM run_labels ORDER BY last_seen DESC")
    for row in rows:
        if row["run_id"] in grouped:
            grouped[row["run_id"]].append(row)
    return {
        run_id: {
            "labels": [list(pair) for pair in dict.fromkeys((row["key"], row["value"]) for row in held if row["key"])],
            "places": [place.text for place in _best_places(held)],
        }
        for run_id, held in grouped.items()
    }


def _matched(rows: list[sqlite3.Row], needle: str, key: str) -> list[tuple[bool, str, str, list[sqlite3.Row]]]:
    """How one run answers a search: the labels that hold the text, else the run itself through its id, repository or branch. An exact answer drops the partial ones."""
    labelled: dict[tuple[str, str], list[sqlite3.Row]] = {}
    for row in rows:
        if row["key"] and key in ("", row["key"]) and needle in row["value"].casefold():
            labelled.setdefault((row["key"], row["value"]), []).append(row)
    found = [(value.casefold() == needle, name, value, held) for (name, value), held in labelled.items()]
    if not key:
        run_id = rows[0]["run_id"]
        if needle in run_id.casefold():
            found.append((run_id.casefold() == needle, "run", run_id, rows))
        for name in ("repository", "branch"):
            for value in sorted({row[name] for row in rows if needle in row[name].casefold()}):
                found.append((value.casefold() == needle, name, value, [row for row in rows if row[name] == value]))
    exact = [one for one in found if one[0]]
    return exact or found[: len(labelled)] or found[:1]


@reading
def search(value: str, key: str = "", workflow: str = "") -> list[Match]:
    """Every run that answers to ``value``: exact matches first, then partial ones, newest first in each."""
    needle = value.strip().casefold()
    if not needle:
        return []
    runs: dict[tuple[str, str, str], list[sqlite3.Row]] = {}
    for row in read_connection().execute("SELECT * FROM run_labels WHERE ? IN ('', workflow)", (workflow,)):
        runs.setdefault((row["workflow"], row["run_id"], row["run_dir"]), []).append(row)
    found = [
        Match(
            key=name,
            value=text,
            exact=exact,
            workflow=run[0],
            run_id=run[1],
            run_dir=run[2],
            places=_best_places(held),
            first_seen=min(row["first_seen"] for row in held),
            last_seen=max(row["last_seen"] for row in held),
        )
        for run, rows in runs.items()
        for exact, name, text, held in _matched(rows, needle, key)
    ]
    return sorted(found, key=lambda one: (not one.exact, -one.last_seen, one.run_id))
