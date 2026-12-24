"""A work item's own flow tree: the steps its time and cost went to."""
from __future__ import annotations

import pytest
from test_breakdown import _DB, _live, _span, _turn

from groom import activity, overview, store

RUN = "steps"
STATE = {"workhorse.span_kind": "state", "workhorse.depth": 1}


def _story(item: str, at: float) -> list[dict]:
    tag = {"work_id": item}
    inner = {"workhorse.depth": 2, **tag}
    return [
        _span(f"{item}-dev", RUN, "", "dev", "dev", at, 200.0, {"workhorse.depth": 0, **tag}),
        _span(f"{item}-build", RUN, f"{item}-dev", "build", "build", at, 150.0, {**STATE, **tag}),
        _span(f"{item}-code", RUN, f"{item}-build", "code", "code", at, 105.0, inner),
        _turn(f"{item}-code-t", RUN, f"{item}-code", "code", at, 100.0, 4.0, item),
        _span(f"{item}-tests", RUN, f"{item}-build", "tests", "tests", at + 110, 40.0, inner),
    ]


def _leaves(rows: list[dict]) -> dict[str, tuple[float, float | None]]:
    found: dict[str, tuple[float, float | None]] = {}
    for row in rows:
        if "node" in row:
            found[row["node"]] = (row["time_s"], row["cost_usd"])
        found |= _leaves(row["children"])
    return found


def test_an_item_reads_the_time_and_cost_of_each_of_its_steps():
    with _DB():
        store.insert_spans([*_story("a", 1000.0), *_story("b", 2000.0)])
        rows = {row["work_id"]: row for row in overview.run_overview(RUN)["items"]["rows"]}
        assert [row["name"] for row in rows["a"]["flows"]] == ["dev"]
        assert _leaves(rows["a"]["flows"]) == {"code": (100.0, 4.0), "tests": (40.0, None)}
        assert rows["a"]["seconds"] == 140.0


def test_a_step_of_no_item_is_read_under_the_outside_row():
    with _DB():
        setup = _span("setup", RUN, "", "setup", "setup", 900.0, 25.0, {"workhorse.depth": 0})
        prepared = _span("early", RUN, "", "early", "early", 950.0, 5.0, {"workhorse.depth": 0, "work_id": "no-turn-yet"})
        store.insert_spans([setup, prepared, *_story("a", 1000.0)])
        outside = overview.run_overview(RUN)["items"]["outside"]
        assert outside["time_s"] == 30.0
        assert _leaves(outside["flows"]) == {"setup": (25.0, None), "early": (5.0, None)}


def test_a_turn_that_alone_names_its_item_brings_its_node_with_it():
    with _DB():
        _live()
        items = overview.run_overview("live")["items"]
        rows = {row["work_id"]: row for row in items["rows"]}
        assert _leaves(rows["a"]["flows"]) == {"build": (180.0, 4.0)}
        assert rows["a"]["flows"][0]["children"][0]["visits"] == 2
        assert _leaves(items["outside"]["flows"]) == {"lint": (30.0, None), "build": (10.0, 0.5), "report": (5.0, None)}


def test_the_trees_of_every_item_and_of_the_outside_row_add_up_to_the_run():
    with _DB():
        _live()
        data = overview.run_overview("live")
        parts = [*data["items"]["rows"], data["items"]["outside"]]
        trees = [row for part in parts for row in part["flows"]]
        assert sum(row["time_s"] for row in trees) == pytest.approx(data["time_s"])
        assert sum(row["cost_usd"] or 0 for row in trees) == pytest.approx(data["figures"]["cost_usd"])


def test_the_timeline_heads_an_item_with_the_overviews_time():
    with _DB():
        store.insert_spans(_story("a", 1000.0))
        [item] = activity.timeline(RUN)["items"]
        assert item["time_s"] == 140.0
        assert item["time_s"] == sum(one["time_s"] for one in item["passes"])
