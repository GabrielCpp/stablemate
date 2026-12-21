"""The work ledger: each agent turn, filed under every unit of work its workflow declared."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from groom.store.connection import STORE, read_connection, reading, register_table, resilient
from groom.store.costs import _charge, _charges, _duration

MARK = "workhorse.label."
SUCCESS = "success"

_DDL = """
CREATE TABLE IF NOT EXISTS turn_work (
    span_id TEXT NOT NULL,
    kind    TEXT NOT NULL,
    value   TEXT NOT NULL,
    PRIMARY KEY (span_id, kind, value)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS turn_work_unit ON turn_work(kind, value);
CREATE TABLE IF NOT EXISTS turn_work_cursor (
    name  TEXT PRIMARY KEY,
    rowid INTEGER NOT NULL
);
"""

register_table("turn_work", _DDL, ())

_TURNS_AFTER = (
    "SELECT rowid, span_id, parent_id, attrs_json FROM spans"
    " WHERE name = 'agent_turn' AND rowid > ? ORDER BY rowid LIMIT ?"
)

_UNFILED = (
    "SELECT span_id, parent_id, attrs_json FROM spans"
    " WHERE name = 'agent_turn' AND span_id NOT IN (SELECT span_id FROM turn_work)"
)

_PARENT = "SELECT parent_id, attrs_json FROM spans WHERE span_id = ?"

_BATCH = 2000

_DEPTH = 12

Reader = Callable[[Mapping[str, Any]], dict[str, list[str]]]


@dataclass(frozen=True, slots=True)
class Unit:
    """One unit of work: a label kind a workflow declared, and its value."""

    kind: str
    value: str

    @classmethod
    def parse(cls, text: str) -> Unit:
        kind, sep, value = text.partition("=")
        if not sep or not kind.strip() or not value.strip():
            raise ValueError(f"a unit of work is KIND=ID, got {text!r}")
        return cls(kind.strip(), value.strip())


def marked(attrs: Mapping[str, Any]) -> dict[str, list[str]]:
    """The labels a workflow declared on one span, each value split where a label lists several."""
    return {
        key[len(MARK):]: str(value).split()
        for key, value in attrs.items()
        if key.startswith(MARK) and str(value).strip()
    }


def renamed(names: Mapping[str, str]) -> Reader:
    """A reader of the attributes `names` maps to a kind, for runs recorded before workflows declared labels."""

    def read(attrs: Mapping[str, Any]) -> dict[str, list[str]]:
        return {
            kind: str(attrs[key]).split()
            for kind, key in names.items()
            if str(attrs.get(key) or "").strip()
        }

    return read


def _lineage(conn: sqlite3.Connection, row: sqlite3.Row) -> Iterator[dict[str, Any]]:
    yield json.loads(row["attrs_json"] or "{}")
    parent_id, seen = row["parent_id"], 0
    while parent_id and seen < _DEPTH:
        above = conn.execute(_PARENT, (parent_id,)).fetchone()
        if above is None:
            return
        yield json.loads(above["attrs_json"] or "{}")
        parent_id, seen = above["parent_id"], seen + 1


def _filed(conn: sqlite3.Connection, row: sqlite3.Row, read: Reader) -> Iterable[tuple[str, str, str]]:
    """Each unit the turn served: for every kind, the nearest span that names one, the turn first."""
    found: dict[str, list[str]] = {}
    for attrs in _lineage(conn, row):
        for kind, values in read(attrs).items():
            found.setdefault(kind, values)
    return ((row["span_id"], kind, value) for kind, values in found.items() for value in values)


@resilient
def catch_up() -> int:
    """File every turn the ledger has not seen under the labels its workflow declared; turns filed."""
    filed = 0
    with STORE.writing() as conn:
        cursor = conn.execute("SELECT rowid FROM turn_work_cursor WHERE name = 'marked'").fetchone()
        last = cursor["rowid"] if cursor else 0
        while turns := conn.execute(_TURNS_AFTER, (last, _BATCH)).fetchall():
            for turn in turns:
                rows = list(_filed(conn, turn, marked))
                if rows:
                    conn.execute("DELETE FROM turn_work WHERE span_id = ?", (turn["span_id"],))
                    conn.executemany("INSERT OR IGNORE INTO turn_work VALUES (?, ?, ?)", rows)
                    filed += 1
            last = turns[-1]["rowid"]
        conn.execute(
            "INSERT INTO turn_work_cursor (name, rowid) VALUES ('marked', ?)"
            " ON CONFLICT (name) DO UPDATE SET rowid = excluded.rowid",
            (last,),
        )
    return filed


@resilient
def backfill(names: Mapping[str, str]) -> int:
    """File the turns that declared no label under the attributes `names` maps to each kind; turns filed."""
    filed, read = 0, renamed(names)
    with STORE.writing() as conn:
        for turn in conn.execute(_UNFILED).fetchall():
            rows = list(_filed(conn, turn, read))
            if rows:
                conn.executemany("INSERT OR IGNORE INTO turn_work VALUES (?, ?, ?)", rows)
                filed += 1
    return filed


def repository(checkouts_json: str | None, workspace: str | None) -> str:
    """The repository a turn's agent worked in: the name of the checkout it ran from."""
    for checkout in json.loads(checkouts_json or "[]"):
        if checkout.get("role") == "cwd":
            origin = str(checkout.get("origin") or checkout.get("root") or "")
            return PurePosixPath(origin.rstrip("/")).name.removesuffix(".git")
    return PurePosixPath((workspace or "").rstrip("/")).name


@dataclass(frozen=True, slots=True)
class Spend:
    """What a set of turns cost and took."""

    turns: int
    cost_usd: float
    est_cost_usd: float
    agent_hours: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "turns": self.turns,
            "cost_usd": round(self.cost_usd, 2),
            "est_cost_usd": round(self.est_cost_usd, 2),
            "agent_hours": round(self.agent_hours, 2),
        }


@dataclass(frozen=True, slots=True)
class RunVisit:
    """One run that served a unit of work: when it first and last worked on it, the processes it took, how it ended and what it waited on."""

    run_dir: str
    run_id: str
    first_ts: float
    last_ts: float
    processes: int
    ending: str
    cap_wait_s: float
    operator_wait_s: float
    spend: Spend

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_dir": self.run_dir,
            "run_id": self.run_id,
            "first_ts": self.first_ts,
            "last_ts": self.last_ts,
            "processes": self.processes,
            "ending": self.ending,
            "cap_wait_s": round(self.cap_wait_s),
            "operator_wait_s": round(self.operator_wait_s),
            **self.spend.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class WorkSpend:
    """A unit of work's spend, whole, split by repository and workflow, and run by run in the order the runs took it up."""

    unit: Unit
    total: Spend
    runs: list[RunVisit]
    by_repository: dict[str, Spend]
    by_workflow: dict[str, Spend]

    @property
    def outcome(self) -> str:
        """How the run that last worked on the unit ended, or an empty string when no run recorded an ending."""
        return self.runs[-1].ending if self.runs else ""

    @property
    def unfinished_cost_usd(self) -> float:
        """What the unit cost in runs that ended in any way but success, or have not ended."""
        return sum(run.spend.cost_usd for run in self.runs if run.ending != SUCCESS)

    def to_dict(self) -> dict[str, Any]:
        return {
            "unit": f"{self.unit.kind}={self.unit.value}",
            "outcome": self.outcome,
            "unfinished_cost_usd": round(self.unfinished_cost_usd, 6),
            "total": self.total.to_dict(),
            "runs": [run.to_dict() for run in self.runs],
            "by_repository": {key: spend.to_dict() for key, spend in self.by_repository.items()},
            "by_workflow": {key: spend.to_dict() for key, spend in self.by_workflow.items()},
        }


@dataclass(frozen=True, slots=True)
class _Turn:
    run_dir: str
    run_id: str
    start_ts: float
    repository: str
    workflow: str
    cost_usd: float
    est_cost_usd: float
    ms: float


def _sum(turns: list[_Turn]) -> Spend:
    return Spend(
        turns=len(turns),
        cost_usd=sum(turn.cost_usd for turn in turns),
        est_cost_usd=sum(turn.est_cost_usd for turn in turns),
        agent_hours=sum(turn.ms for turn in turns) / 3_600_000,
    )


def _split(turns: list[_Turn], key: Callable[[_Turn], str]) -> dict[str, Spend]:
    groups: dict[str, list[_Turn]] = {}
    for turn in turns:
        groups.setdefault(key(turn), []).append(turn)
    return {name: _sum(group) for name, group in sorted(groups.items())}


@reading
def _unit_turns(unit: Unit) -> list[_Turn]:
    scope = "span_id IN (SELECT span_id FROM turn_work WHERE kind = ? AND value = ?)"
    params = (unit.kind, unit.value)
    rows = read_connection().execute(
        f"{_charges(f'run_id IN (SELECT run_id FROM spans WHERE {scope})')}"  # noqa: S608 — scope is a literal clause
        "SELECT run_id, run_dir, start_ts, workflow, repositories_start, workspace_start,"
        f" {_charge} AS cost_usd, est_cost_usd, {_duration} AS ms"
        f" FROM spans LEFT JOIN charges USING (span_id)"
        f" WHERE name = 'agent_turn' AND {scope}"
        " ORDER BY start_ts",
        (*params, *params),
    )
    return [
        _Turn(
            run_dir=row["run_dir"] or "",
            run_id=row["run_id"],
            start_ts=row["start_ts"],
            repository=repository(row["repositories_start"], row["workspace_start"]),
            workflow=row["workflow"] or "",
            cost_usd=row["cost_usd"] or 0.0,
            est_cost_usd=row["est_cost_usd"] or 0.0,
            ms=row["ms"] or 0.0,
        )
        for row in rows
    ]


_WAITED = "CASE WHEN json_extract(attrs_json, '$.\"workhorse.wait_kind\"') = ? THEN end_ts - start_ts ELSE 0 END"

_FACTS = (
    "SELECT MAX(resume_generation) AS processes,"  # noqa: S608 — the wait expression is a literal
    f" SUM({_WAITED}) AS cap_wait_s, SUM({_WAITED}) AS operator_wait_s,"
    " (SELECT ending FROM run_summary WHERE run_id = ?) AS ending"
    " FROM spans WHERE run_id = ? AND run_dir = ?"
)


@reading
def _facts(run_id: str, run_dir: str) -> sqlite3.Row:
    return read_connection().execute(_FACTS, ("cap", "operator", run_id, run_id, run_dir)).fetchone()


def _visit(run_dir: str, run_id: str, turns: list[_Turn]) -> RunVisit:
    facts = _facts(run_id, run_dir)
    return RunVisit(
        run_dir=run_dir,
        run_id=run_id,
        first_ts=turns[0].start_ts,
        last_ts=turns[-1].start_ts,
        processes=int(facts["processes"] or 1),
        ending=facts["ending"] or "",
        cap_wait_s=facts["cap_wait_s"] or 0.0,
        operator_wait_s=facts["operator_wait_s"] or 0.0,
        spend=_sum(turns),
    )


def _runs(turns: list[_Turn]) -> list[RunVisit]:
    groups: dict[tuple[str, str], list[_Turn]] = {}
    for turn in turns:
        groups.setdefault((turn.run_dir, turn.run_id), []).append(turn)
    return [_visit(run_dir, run_id, group) for (run_dir, run_id), group in groups.items()]


def work_spend(unit: Unit) -> WorkSpend:
    """What one unit of work cost, summed over every run, repository and workflow that served it."""
    turns = _unit_turns(unit)
    return WorkSpend(
        unit=unit,
        total=_sum(turns),
        runs=_runs(turns),
        by_repository=_split(turns, lambda turn: turn.repository),
        by_workflow=_split(turns, lambda turn: turn.workflow),
    )
