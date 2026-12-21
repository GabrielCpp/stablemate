"""The work ledger answers one unit of work's spend with the charges every other view uses."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from groom import cli, digest, store
from groom.store import run_cache, work
from groom.store.connection import STORE

START = 1_000_000.0


@pytest.fixture(autouse=True)
def _db() -> Iterator[None]:
    with tempfile.TemporaryDirectory() as folder:
        previous = os.environ.get("GROOM_DB")
        os.environ["GROOM_DB"] = str(Path(folder) / "groom.db")
        store.reset()
        yield
        store.reset()
        if previous is None:
            os.environ.pop("GROOM_DB", None)
        else:
            os.environ["GROOM_DB"] = previous


def _checkouts(name: str) -> str:
    return json.dumps([
        {"role": "cwd", "origin": f"https://example.com/acme/{name}.git", "root": f"/w/{name}"},
        {"role": "add_dir", "origin": "https://example.com/acme/notes.git", "root": "/w/notes"},
    ])


def _turn(
    span_id: str,
    run: str,
    at: float,
    session: str,
    reported: float,
    labels: dict[str, str],
    repository: str = "api-service",
    parent: str = "",
) -> dict[str, Any]:
    return {
        "span_id": span_id,
        "trace_id": "aa" * 16,
        "parent_id": parent,
        "run_id": run,
        "workflow": "coder",
        "repo": "",
        "branch": "main",
        "node": "dev",
        "name": "agent_turn",
        "run_dir": f"/w/api-service/.agents/runs/coder-{run}",
        "start_ts": at,
        "end_ts": at + 60,
        "status": "ok",
        "attrs": {
            "backend": "claude",
            "session.id": session,
            "total_cost_usd": reported,
            "usage.output_tokens": 10,
            "duration_ms": 60_000,
            "workhorse.repositories.start": _checkouts(repository),
            **{f"{work.MARK}{key}": value for key, value in labels.items()},
        },
        "resume_generation": 1,
    }


def _node(span_id: str, run: str, at: float, attrs: dict[str, Any]) -> dict[str, Any]:
    return {**_turn(span_id, run, at, "", 0.0, {}), "name": "node:dev", "attrs": attrs}


def _seed() -> None:
    store.insert_spans([
        _turn("a1", "run-a", START, "s-a", 1.0, {"story": "S1", "epic": "E1"}),
        _turn("a2", "run-a", START + 100, "s-a", 3.0, {"story": "S1", "epic": "E1"}, repository="web-app"),
        _turn("a3", "run-a", START + 200, "s-a", 6.0, {"story": "S2", "epic": "E1"}),
        _turn("b1", "run-b", START + 1000, "s-b", 2.0, {"story": "S1", "epic": "E1"}),
        _turn("b2", "run-b", START + 1100, "s-b", 2.5, {"stories": "S1 S2", "epic": "E1"}),
        _turn("b3", "run-b", START + 1200, "s-b", 4.0, {}),
    ])


def test_a_story_sums_its_session_charges_across_runs_and_repositories() -> None:
    _seed()
    work.catch_up()

    found = work.work_spend(work.Unit("story", "S1"))

    assert found.total.turns == 3
    assert found.total.cost_usd == pytest.approx(1.0 + 2.0 + 2.0)
    assert found.total.agent_hours == pytest.approx(3 / 60)
    assert {name: spend.cost_usd for name, spend in found.by_repository.items()} == {
        "api-service": pytest.approx(3.0),
        "web-app": pytest.approx(2.0),
    }
    assert [run.run_dir for run in found.runs] == [
        "/w/api-service/.agents/runs/coder-run-a",
        "/w/api-service/.agents/runs/coder-run-b",
    ]


def test_an_epic_costs_what_the_cost_view_charges_for_its_turns() -> None:
    _seed()
    work.catch_up()

    epic = work.work_spend(work.Unit("epic", "E1")).total.cost_usd
    charged = sum(row["cost_usd"] for run in ("run-a", "run-b") for row in store.node_costs(run=run))

    assert epic == pytest.approx(charged - 1.5)
    assert epic == pytest.approx(6.0 + 2.5)


def test_a_turn_serving_two_stories_is_filed_under_each() -> None:
    _seed()
    work.catch_up()

    assert work.work_spend(work.Unit("stories", "S2")).total.cost_usd == pytest.approx(0.5)
    assert work.work_spend(work.Unit("stories", "S1")).total.turns == 1


def test_catch_up_files_only_turns_it_has_not_seen() -> None:
    _seed()
    assert work.catch_up() == 5
    store.insert_spans([_turn("c1", "run-c", START + 2000, "s-c", 1.0, {"story": "S3"})])

    assert work.catch_up() == 1
    assert work.work_spend(work.Unit("story", "S3")).total.turns == 1


def test_backfill_reads_an_older_run_by_the_attribute_on_the_span_above_the_turn() -> None:
    store.insert_spans([
        _node("visit", "run-old", START, {"epic": "E9", "work_id": "S9"}),
        {**_turn("old1", "run-old", START + 5, "s-o", 2.0, {}, parent="visit")},
        _turn("old2", "run-old", START + 70, "s-o", 5.0, {}),
    ])
    work.catch_up()

    assert work.backfill({"story": "work_id", "epic": "epic"}) == 1

    assert work.work_spend(work.Unit("story", "S9")).total.cost_usd == pytest.approx(2.0)
    assert work.work_spend(work.Unit("epic", "E9")).total.turns == 1


def test_a_unit_is_kind_equals_id() -> None:
    assert work.Unit.parse(" story = PRED-1 ") == work.Unit("story", "PRED-1")
    with pytest.raises(ValueError, match="KIND=ID"):
        work.Unit.parse("PRED-1")


def test_the_digest_charges_a_run_what_the_cost_view_and_the_ledger_charge() -> None:
    _seed()
    idle = _turn("a4", "run-a", START + 300, "s-a", 2.0, {"story": "S2", "epic": "E1"})
    idle["attrs"].update({
        "usage.input_tokens": 0,
        "usage.output_tokens": 0,
        "usage.cache_read_input_tokens": 0,
        "usage.cache_creation_input_tokens": 0,
    })
    store.insert_spans([idle])
    work.catch_up()

    window = digest.build_digest("run-a", START - 1, START + 1000, now=START + 1000).window
    charged = sum(row["cost_usd"] for row in store.node_costs(run="run-a"))
    filed = work.work_spend(work.Unit("epic", "E1")).runs[0].spend

    profiled = sum(span["profile_cost_usd"] or 0.0 for span in run_cache.run_spans("run-a") if span["name"] == "agent_turn")

    assert window.cost_usd == pytest.approx(charged)
    assert window.cost_usd == pytest.approx(profiled)
    assert window.cost_usd == pytest.approx(filed.cost_usd)
    assert window.cost_usd == pytest.approx(6.0)


def test_the_runs_of_a_unit_come_in_the_order_they_took_it_up_with_their_waits() -> None:
    _seed()
    late = _turn("b4", "run-b", START + 1300, "s-b", 5.0, {"story": "S1"})
    late["resume_generation"] = 3
    wait = {**_node("w1", "run-b", START + 1250, {"workhorse.span_kind": "wait", "workhorse.wait_kind": "cap"}),
            "end_ts": START + 1250 + 1800}
    store.insert_spans([late, wait])
    work.catch_up()

    runs = work.work_spend(work.Unit("story", "S1")).runs

    assert [(run.run_id, run.processes, run.spend.turns) for run in runs] == [("run-a", 1, 2), ("run-b", 3, 2)]
    assert runs[1].cap_wait_s == 1800
    assert runs[1].operator_wait_s == 0


def test_groom_work_prints_a_unit_and_refuses_one_with_no_turn(capsys: pytest.CaptureFixture[str]) -> None:
    _seed()

    cli.main(["work", "epic=E1"])
    shown = capsys.readouterr().out
    assert "epic=E1" in shown
    assert "coder-run-a" in shown
    assert "stops: run folder not on this machine" in shown

    with pytest.raises(SystemExit):
        cli.main(["work", "epic=E404"])
    assert "no turn is filed under epic=E404" in capsys.readouterr().err


def test_a_unit_reads_its_outcome_from_the_last_run_and_counts_what_unfinished_runs_spent() -> None:
    _seed()
    work.catch_up()
    with STORE.writing() as conn:
        conn.execute("INSERT INTO run_summary (run_id, state, last_ts, ending) VALUES ('run-a', 'ready', 0, 'interrupted'), ('run-b', 'ready', 0, 'success')")

    found = work.work_spend(work.Unit("story", "S1"))

    assert found.outcome == "success"
    assert found.unfinished_cost_usd == pytest.approx(found.runs[0].spend.cost_usd)


def test_a_unit_whose_runs_recorded_no_ending_has_no_outcome() -> None:
    _seed()
    work.catch_up()

    found = work.work_spend(work.Unit("story", "S1"))

    assert found.outcome == ""
    assert found.unfinished_cost_usd == pytest.approx(found.total.cost_usd)
