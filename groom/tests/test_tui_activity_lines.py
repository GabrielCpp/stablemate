from __future__ import annotations

import _activity_support as at
import pytest

from groom.tui.activity import Filters, Follow, Line, lines, next_problem
from groom.tui.activity_rows import line_text
from groom.tui.activity_words import empty_text
from groom.tui.reading import entry_reading, raw_note, tool_runs, turn_reading
from groom.tui.subject import Subject


def keys(shown: list[Line]) -> list[str]:
    return [line.key for line in shown if line.kind not in ("item", "pass")]


def test_a_live_run_opens_the_item_at_work_and_folds_the_done_ones():
    shown = lines(at.timeline(), Filters(), {}, {})
    assert [(line.key, line.open) for line in shown if line.kind == "item"] == [
        ("item:first-item", False), ("item:second-item", True),
    ]
    assert keys(shown) == [at.BUILD, at.CHURN, at.REVIEW]


def test_a_failed_turn_is_marked_and_its_failure_is_not_a_second_row():
    shown = {line.key: line for line in lines(at.timeline(), Filters(), {}, {})}
    assert shown[at.BUILD].problem
    assert at.FAILED not in shown


@pytest.mark.parametrize(
    ("filters", "hits", "expected"),
    [
        (Filters(problems=True), {}, [at.FAILED, at.CHURN]),
        (Filters(query="  PLANNED "), {}, [at.PLAN]),
        (Filters(query="buried"), {at.REVIEW: "a buried line"}, [at.REVIEW]),
        (Filters(query="step 2"), {}, [at.STEP]),
        (Filters(query="repeated", problems=True), {}, [at.CHURN]),
        (Filters(query="nowhere"), {}, []),
        (Filters(item="first-item"), {}, []),
    ],
)
def test_a_filter_keeps_only_the_rows_it_names(filters, hits, expected):
    assert keys(lines(at.timeline(), filters, hits, {})) == expected


def test_a_transcript_match_shows_the_line_that_matched():
    [found] = [one for one in lines(at.timeline(), Filters(query="buried"), {at.REVIEW: "a buried line"}, {}) if one.kind == "turn"]
    assert "in transcript: a buried line" in line_text(found, 400.0).plain


@pytest.mark.parametrize(("steps", "expected"), [(False, ["steps:step:1", at.PLAN]), (True, ["steps:step:1", "step:1", at.STEP, at.PLAN])])
def test_passed_steps_stay_folded_until_steps_are_on(steps, expected):
    folds = {"item:first-item": True, "pass:first-item|dev|1": True, "item:second-item": False}
    assert keys(lines(at.timeline(), Filters(steps=steps), {}, folds)) == expected


def test_a_turn_left_running_by_a_dead_run_reads_as_unrecorded():
    assert at.timeline(running=False).rows[at.REVIEW]["status"] == "unrecorded"


def test_the_newest_moment_is_the_last_turn_or_the_last_problem():
    assert at.timeline().newest() == at.REVIEW
    assert at.timeline().newest(problems=True) == at.CHURN


def test_next_problem_walks_forward_and_wraps_around():
    shown = lines(at.timeline(), Filters(), {}, {})
    first = next_problem(shown, 0)
    second = next_problem(shown, first)
    assert [shown[one].key for one in (first, second)] == [at.BUILD, at.CHURN]
    assert next_problem(shown, second) == first


def test_moving_off_the_newest_row_pauses_and_counts_what_arrives():
    follow = Follow(on=True, aimed="c")
    follow.moved("b", "c", {"a", "b", "c"})
    assert not follow.on
    assert follow.arrived({"a", "b", "c", "d"}) == 1
    follow.moved("d", "d", {"a", "b", "c", "d"})
    assert follow.on
    assert follow.arrived({"a", "b", "c", "d", "e"}) == 0


def tool(name: str, failed: bool = False) -> dict:
    return {"kind": "tool", "key": name, "name": name.split("-")[0], "failed": failed, "duration_s": 2.0}


def test_three_tools_in_a_row_fold_into_one_line_and_a_failed_one_stands_alone():
    out = tool_runs([tool("Read-1"), tool("Read-2"), tool("Bash-3"), tool("Bash-4", failed=True), tool("Read-5")])
    assert [(one["kind"], one.get("label")) for one in out] == [("run", "2 Read · 1 Bash · 6s"), ("tool", None), ("tool", None)]
    assert out[1]["open"]


def test_a_turn_reads_its_prompt_thinking_and_messages_in_order():
    reading = turn_reading(at.turn(at.PLAN, at.said("planned")), True, 400.0)
    assert [one["role"] for one in reading.entries] == ["Prompt · 3 words", "Thinking", "assistant"]
    assert "1m" in reading.head.plain
    assert "$1.50" in reading.head.plain


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"prompt": "", "thinking": ""}, "did not record the prompt or the thinking"),
        ({"cut": True}, "Earlier output of this turn is not shown."),
        ({}, "recorded no messages"),
    ],
)
def test_a_turn_says_what_its_record_lacks(fields, expected):
    reading = turn_reading(at.turn(at.PLAN, **fields), True, 400.0)
    assert any(expected in one.get("label", "") for one in reading.entries)


def test_a_problem_reads_what_happened_and_offers_what_came_next():
    reading = entry_reading(at.problem(), 400.0)
    assert [one["text"] for one in reading.entries] == [
        "The build ran five times.", "The review turn ran. n opens that turn.",
    ]
    assert reading.next == at.REVIEW


def test_a_gate_shows_its_question_and_the_answer_it_got():
    data = {
        "kind": "gate", "key": "gate:1", "question": "Which store?", "answer": "sqlite", "taken": True, "readable": True,
        "head": {"work_id": "", "flow": "", "pass": 0, "state": "answered", "started_ts": 1.0, "ended_ts": 121.0,
                 "waited_s": 120.0, "path": "gate.md"},
        "next": None,
    }
    reading = entry_reading(data, 400.0)
    assert "answered in 2m" in reading.head.plain
    assert [one["text"] for one in reading.entries] == ["Which store?", "sqlite"]


@pytest.mark.parametrize(
    ("metrics", "shown", "expected"),
    [
        (False, 50, "This run has 1,200 records, with 300 metric samples hidden. Showing the newest 50."),
        (True, 1200, "This run has 1,200 records, 300 of them metric samples. Showing all of them."),
    ],
)
def test_the_raw_note_says_how_much_of_the_record_is_shown(metrics, shown, expected):
    assert raw_note(1200, 300, metrics, shown).endswith(expected)


def test_a_live_run_with_nothing_yet_says_when_it_was_last_heard():
    subject = Subject("k", {}, {"strip": {"beat_ts": 70.0}})
    assert "last beat 30s ago" in empty_text(at.timeline(items=[], rows=[]), Filters(), subject, 100.0)
