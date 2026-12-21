"""``groom where``: runs found by what they worked on, printed with where the work landed."""
from __future__ import annotations

import json

import pytest
from _label_support import checkout, step, worked
from test_run_clock import _DB

from groom import cli, cli_where, run_labels


@pytest.fixture(autouse=True)
def _store():
    with _DB():
        run_labels.record([
            worked("run-1", {"story": "S-1", "epic": "A-1"}, workflow="coder"),
            step("run-2", {"epic": "A-1"}, at=5000, workflow="author", before=[checkout("/work/docs", "main", "d1", role="cwd")]),
        ])
        yield


def _said(capsys, *argv: str) -> str:
    cli.main(["where", *argv])
    return capsys.readouterr().out


def test_a_story_prints_its_run_the_label_that_matched_and_the_branch_the_work_landed_on(capsys):
    out = _said(capsys, "S-1")
    assert "coder run-1" in out
    assert "  story S-1\n  acme@epic/A-1\n" in out
    assert out.endswith("\n1 run(s).\n")


def test_an_epic_finds_the_runs_of_every_workflow_and_the_flags_narrow_them(capsys):
    every = _said(capsys, "A-1")
    assert "coder run-1" in every and "author run-2" in every
    assert "docs@main  (ran here)" in every
    assert "2 run(s)." in every
    assert "run-1" not in _said(capsys, "A-1", "--workflow", "author")
    assert "no runs match 'A-1', key story" in _said(capsys, "A-1", "--key", "story")


def test_a_partial_match_says_so(capsys):
    assert "story S-1  (partial match)" in _said(capsys, "s-")


def test_an_unknown_value_says_that_no_run_matches(capsys):
    assert "no runs match 'NOPE-1'" in _said(capsys, "NOPE-1")
    assert json.loads(_said(capsys, "NOPE-1", "--json")) == []


def test_json_holds_the_whole_match(capsys):
    [one] = json.loads(_said(capsys, "S-1", "--json"))
    assert one["places"] == [{"repository": "acme", "branch": "epic/A-1", "standing": "own branch"}]
    assert (one["run"], one["workflow"], one["key"], one["value"], one["exact"]) == ("run-1", "coder", "story", "S-1", True)


def test_a_long_answer_is_cut_and_says_how_many_matched(capsys):
    run_labels.record([step(f"many-{at}", {"epic": "B-7"}, at=at) for at in range(cli_where.SHOWN + 3)])
    out = _said(capsys, "B-7")
    assert out.count("epic B-7") == cli_where.SHOWN
    assert f"{cli_where.SHOWN + 3} run(s), the first {cli_where.SHOWN} of {cli_where.SHOWN + 3} matches shown" in out
