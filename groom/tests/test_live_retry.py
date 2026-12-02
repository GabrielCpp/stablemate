from __future__ import annotations

from test_activity_groups import BASE, _pass, _seed
from test_run_clock import RUN, _DB

from groom import activity, store

SLUG = "001-00011-qa-book"


def _failed_turn() -> float:
    spans = _pass("d", "qa", BASE + 2000, "retry-me", [], turn=(60, 1.0), slug=SLUG)
    turn = next(one for one in spans if one["name"] == "agent_turn")
    turn["status"] = "ERROR"
    for one in spans:
        one["run_id"] = RUN
    store.insert_spans(spans)
    return float(turn["start_ts"]) + 60


def _live(at: float) -> dict[str, list[dict]]:
    update = {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": "Still working."}}
    return {SLUG: [{"key": f"{SLUG}:0", "slug": SLUG, "ts": at, "node": "qa-book", "parent": "", "update": update}]}


def _row(live: dict[str, list[dict]] | None) -> dict:
    return next(row for row in activity.timeline(RUN, live)["rows"] if row["slug"] == SLUG)


def test_a_failed_attempt_whose_retry_still_streams_reads_running() -> None:
    with _DB():
        _seed()
        ended = _failed_turn()
        row = _row(_live(ended + 600))
    assert row["status"] == "running" and row["ended_ts"] is None


def test_a_failed_attempt_with_no_later_output_still_reads_failed() -> None:
    with _DB():
        _seed()
        ended = _failed_turn()
        assert _row(_live(ended - 5))["status"] == "failed"
        assert _row(None)["status"] == "failed"
