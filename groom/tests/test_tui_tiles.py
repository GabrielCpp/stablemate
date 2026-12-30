from __future__ import annotations

import _overview_support as ov
import pytest

from groom.tui.tiles import strip_table, tiles
from groom.tui.widgets.fleet import row_text

ENDED = {"ending": "success", "ending_label": "success", "ended_ts": 10.0}
COMPARE = {
    "per_item_usd": 6.25, "per_item_est_usd": None, "vs_pct": 25.0, "vs_median_usd": 5.0, "vs_runs": 7,
    "ending": "success", "ending_label": "success", "workflow": "coder",
}
UNPRICED = {**ov.FIGURES, "reports_cost": False, "cost_usd": None}
STRIP = {
    "kind": "turn", "node": "implement", "node_since_ts": 0.0, "started_ts": 40.0, "idle_since_ts": 90.0,
    "beat_ts": 95.0, "wait_kind": "", "norm": {"median_s": 30.0, "runs": 9},
}


def tile(label: str, data: dict, running: dict | None = None, ended: dict | None = None) -> str:
    found = next(one for one in tiles(data, running, ended, 100.0) if one[0] == label)
    return f"{found[1]} | {found[2].plain}"


@pytest.mark.parametrize(
    ("label", "figures", "ended", "said"),
    [
        ("Cost so far", ov.FIGURES, None, "$12.50 | as of the last finished turn · 4 of 5 turns priced · $12.50 per active hour"),
        ("Cost", ov.FIGURES, ENDED, "$12.50 | 4 of 5 turns priced"),
        ("Cost", UNPRICED, None, "— | claude reports no cost · est $9.00 at list price"),
        ("Cost", UNPRICED, ENDED, "est $9.00 | estimate: this backend reports no cost"),
        ("Cost", {**UNPRICED, "est_usd": None, "backends": []}, ENDED, "— | This backend reports no cost"),
        ("Work items", ov.FIGURES, None, "2 of 8 | $6.25 per finished item"),
        ("Work items", {**ov.FIGURES, "items_total": None}, None, "— | no item count reported"),
        ("Work items", {**ov.FIGURES, "items_done": 0}, None, "0 of 8 | none finished yet"),
        ("Work items", {**ov.FIGURES, "items_done": 0}, ENDED, "0 of 8 | no item finished, so no cost per item"),
        ("Work items", UNPRICED, None, "2 of 8 | est $4.50 per finished item"),
        ("Work items", {**UNPRICED, "est_usd": None}, None, "2 of 8 | no cost per item without a price"),
    ],
)
def test_a_tile_says_what_the_figure_covers(label: str, figures: dict, ended: dict | None, said: str):
    assert tile(label, ov.overview(figures=figures), ended=ended) == said


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({}, "$6.25 per item +25% vs median of 7 runs"),
        ({"vs_pct": None}, "$6.25 per item, no comparison: the median of 7 other comparable coder runs is $5.00"),
        ({"vs_pct": None, "vs_median_usd": None, "vs_runs": 1},
         "$6.25 per item, no comparison: only 1 other comparable coder run, and it takes 5"),
        ({"vs_pct": None, "vs_median_usd": None, "vs_runs": 0},
         "$6.25 per item, no comparison: no other comparable coder run yet, and it takes 5"),
        ({"ending": "failed", "ending_label": "failed"}, "$6.25 per item, not compared: the run failed"),
        ({"ending": "none"}, "$6.25 per item, not compared: no ending recorded"),
        ({"per_item_usd": None, "per_item_est_usd": 12.6}, "est $13 per item, not compared: an estimate has no median"),
    ],
)
def test_the_cost_of_an_item_is_compared_or_says_why_not(change: dict, said: str):
    assert tile("Work items", ov.overview(compare=COMPARE | change), ended=ENDED) == f"2 of 8 | {said}"


def test_an_open_operator_gate_counts_in_attention():
    waiting = {"wait_kind": "operator", "since_ts": 40.0}
    assert tile("Attention", ov.overview(), waiting) == "2 gates | 2m 0s waiting · 2 problems  (x to read them)"


@pytest.mark.parametrize(
    ("change", "lead", "note"),
    [
        ({}, "In turn", "longer than usual: a turn here usually takes 30s"),
        ({"kind": "step", "norm": {"median_s": 90.0, "runs": 9}}, "In step", "this step usually takes 1m 30s"),
        ({"kind": "between"}, "Between turns", "a turn here usually takes 30s"),
        ({"norm": {"median_s": None, "runs": 1}}, "In turn", "no norm yet: 1 comparable run"),
        ({"norm": None}, "In turn", "reading the norm"),
        ({"kind": "node"}, "In node", "no finished visit to compare yet"),
        ({"kind": "wait", "wait_kind": "operator"}, "Waiting on you", "no norm while waiting"),
        ({"kind": "wait", "wait_kind": "ci"}, "Waiting on ci", "no norm while waiting"),
    ],
)
def test_the_strip_says_where_the_run_is_and_if_that_is_usual(change: dict, lead: str, note: str):
    table = strip_table(STRIP | change, 100.0)
    labels, values = ([str(value) for value in column.cells] for column in table.columns)
    assert values[labels.index(lead)].endswith(note)


ROW = {"status_label": "running", "name": "coder-acme", "node": "plan", "doing": "planning", "gate_count": 0}


@pytest.mark.parametrize(
    ("change", "lines"),
    [
        ({"clock": {"label": "in node", "since_ts": 70.0, "idle_since_ts": None}}, ["planning  in node 30s"]),
        ({"clock": {"label": "in node", "since_ts": 0.0, "idle_since_ts": 10.0}},
         ["planning  in node 1m 40s · agent idle 1m 30s"]),
        ({"ended": {"ending": "failed", "ending_label": "failed", "node": "qa", "ended_ts": 40.0}},
         ["failed at qa  ended 1m 0s ago"]),
        ({"question": "Which one?\nmore", "figures": ov.FIGURES},
         ["planning", "Which one?", "$12.50 4/5 priced  1h 0m active  2/8 items"]),
        ({"figures": UNPRICED | {"items_total": None}}, ["planning", "est $9.00  1h 0m active"]),
        ({"figures": UNPRICED | {"est_usd": None, "items_total": None}}, ["planning", "no cost reported  1h 0m active"]),
        ({"figures": ov.FIGURES | {"finished": False, "items_total": None}}, ["planning", "no cost yet  1h 0m active"]),
    ],
)
def test_a_run_row_shows_its_clock_its_question_and_its_figures(change: dict, lines: list[str]):
    assert [one.strip() for one in row_text(ROW | change, 100.0).plain.split("\n")[1:]] == lines
