from __future__ import annotations

import _history_support as hs
import pytest

from groom.tui import history
from groom.tui.history import EVERYTHING, HistoryFilters

OLD = hs.ended("run-old", ended_ts=hs.NOW - 40 * hs.DAY)


@pytest.mark.parametrize(
    ("filters", "kept"),
    [
        (HistoryFilters(), ["run-a", "run-b"]),
        (HistoryFilters(days=EVERYTHING), ["run-a", "run-b", "run-old"]),
        (HistoryFilters(workflow="author"), ["run-b"]),
        (HistoryFilters(repo="acme"), ["run-a"]),
        (HistoryFilters(ending="failed"), ["run-b"]),
        (HistoryFilters(text="  GLOBEX@main "), ["run-b"]),
        (HistoryFilters(text="nothing"), []),
    ],
)
def test_the_filters_keep_the_runs_that_match_every_choice(filters, kept):
    shown = history.shown_runs([*hs.RUNS, OLD], filters, hs.NOW)
    assert [run["run_id"] for run in shown] == kept


@pytest.mark.parametrize(
    ("fields", "column", "text"),
    [
        ({"priced_turns": 5}, "Cost", "$4.00 5/8"),
        ({"cost_usd": None, "est_usd": 1.5}, "Cost", "est $1.50"),
        ({"cost_usd": None}, "Cost", "—"),
        ({"items_done": 1}, "Items", "1 of 2"),
        ({"items_total": None}, "Items", "—"),
        ({"archived": True}, "Run", "coder run-a archived"),
        ({"ready": False}, "Ending", "reading its summary"),
        ({"ready": False, "unreadable": True}, "Ending", "could not be read (R)"),
        ({"ready": False}, "Turns", "—"),
        ({"repo": "evil\x1b[2Jrepo"}, "Repo", "evilrepo@main"),
    ],
)
def test_a_cell_says_what_is_known_of_the_run(fields, column, text):
    written = history.run_cells(hs.ended("run-a", **fields), history.COLUMNS)
    cells = {name: cell.plain for name, cell in zip(history.COLUMNS, written, strict=True)}
    assert cells[column] == text


def test_the_totals_add_the_runs_shown_and_name_what_is_missing():
    runs = [
        hs.ended("run-a"),
        hs.ended("run-b", ending="failed", cost_usd=None, est_usd=2.0),
        hs.ended("run-c", ready=False),
        hs.ended("run-d", ready=False, unreadable=True),
    ]
    text = history.totals_text(runs, HistoryFilters(), {}).plain
    assert "4 runs" in text
    assert "$6.00 spent, $2.00 of it an estimate, 1 summary still being read, 1 summary could not be read" in text
    assert "1 of 2 ended in success" in text
    assert "median" not in text


@pytest.mark.parametrize(
    ("medians", "text"),
    [
        ({"coder": {"usd": 2.5, "runs": 9}}, "median per coder item, 9 comparable runs"),
        ({"coder": {"usd": 2.5, "runs": 1}}, "— median per coder item: only 1 comparable run, and it takes 5"),
        ({}, "— median per coder item: no comparable run yet, and it takes 5"),
    ],
)
def test_choosing_a_workflow_shows_its_median_once_enough_runs_compare(medians, text):
    assert text in history.totals_text(hs.RUNS, HistoryFilters(workflow="coder"), medians).plain


def test_a_run_counts_as_a_new_failure_only_after_the_last_look():
    def failed(ended_ts: float, status: str = "done") -> dict:
        return {"status": status, "ended": {"failed": True, "ended_ts": ended_ts}}

    runs = [failed(10), failed(30), failed(30, "alive"), {"status": "alive", "ended": None}]
    assert history.failed_since(runs, 20) == 1
