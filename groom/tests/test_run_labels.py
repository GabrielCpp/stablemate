"""What each run worked on: indexed from the marked labels of its steps, kept past the prune, dropped by a purge."""
from __future__ import annotations

import asyncio
import time

from _label_support import HOME, checkout, step, worked
from _settle import until
from test_history import refresh, seed
from test_run_clock import _DB
from test_telemetry import _hermetic_client, _TelemetryEnv, _trace_request

from groom import labelled_history, projection, purge, run_labels, state, store

DAY = 86400.0


def _found(value: str, **limits: str) -> list[str]:
    return [one.run_id for one in run_labels.search(value, **limits)]


def _places(value: str) -> list[str]:
    return [place.text for place in run_labels.search(value)[0].places]


def test_a_label_groom_has_never_heard_of_finds_its_run():
    with _DB():
        run_labels.record([step("r-1", {"parcel": "BOX-9"}, workflow="post-office")])
        [one] = run_labels.search("BOX-9")
    assert (one.run_id, one.workflow, one.key, one.value, one.exact) == ("r-1", "post-office", "parcel", "BOX-9", True)


def test_an_attribute_without_the_mark_and_an_empty_label_are_not_indexed():
    with _DB():
        plain = step("r-1", {"story": ""})
        plain["attrs"]["epic"] = "A-1"
        run_labels.record([plain])
        assert _found("A-1") == []
        assert run_labels.by_run(["r-1"])["r-1"]["labels"] == []


def test_exact_matches_come_first_then_partial_ones_newest_first_in_each():
    with _DB():
        run_labels.record([
            step("partial", {"story": "A-12"}, at=9000),
            step("exact-old", {"story": "A-1"}, at=1000),
            step("exact-new", {"epic": "A-1"}, at=5000),
        ])
        assert _found("a-1") == ["exact-new", "exact-old", "partial"]
        assert _found("A-1", key="story") == ["exact-old", "partial"]
        assert _found("A-1", workflow="other") == []


def test_a_run_answers_to_its_id_repository_and_branch_even_with_no_label():
    with _DB():
        run_labels.record([step("quiet-run", before=[checkout("/work/acme-api", "fix/login", "c1", role="cwd")])])
        for value, key in (("quiet-run", "run"), ("acme-api", "repository"), ("fix/login", "branch")):
            [one] = run_labels.search(value)
            assert (one.run_id, one.key, one.exact) == ("quiet-run", key, True)


def test_the_place_is_the_branch_the_work_moved_not_the_checkout_the_run_started_in():
    with _DB():
        run_labels.record([worked("r-1", {"story": "S-1"}), step("r-1", {"story": "S-1"}, at=2000, before=[checkout(HOME, "main", "m1", role="cwd")])])
        assert _places("S-1") == ["acme@epic/A-1"]


def test_a_branch_that_moved_in_a_shared_checkout_is_marked_as_also_moved_and_comes_after_the_runs_own():
    with _DB():
        main = {"path": HOME, "branch": "main"}
        moved = step("r-1", {"story": "S-1"}, before=[checkout(head="m1", role="cwd", **main)], after=[checkout(head="m2", role="cwd", **main)])
        run_labels.record([moved, worked("r-1", {"story": "S-1"}, at=2000)])
        [one] = run_labels.search("S-1")
    assert [(place.text, place.standing) for place in one.places] == [
        ("acme@epic/A-1", run_labels.OWN), ("acme@main", run_labels.MOVED),
    ]


def test_one_run_id_used_by_two_folders_is_two_runs():
    with _DB():
        run_labels.record([step("all-1", {"story": "S-1"}, run_dir="/a"), step("all-1", {"story": "S-1"}, run_dir="/b")])
        assert sorted(one.run_dir for one in run_labels.search("S-1")) == ["/a", "/b"]


def test_recording_the_same_steps_again_changes_nothing():
    with _DB():
        steps = [worked("r-1", {"story": "S-1"}), worked("r-1", {"story": "S-1"}, at=3000)]
        run_labels.record(steps)
        first = run_labels.search("S-1")
        run_labels.record(steps)
        assert run_labels.search("S-1") == first
        assert (first[0].first_seen, first[0].last_seen) == (1000.0, 3005.0)


def test_labels_outlive_the_cleanup_of_old_steps_and_go_with_a_purge():
    now = time.time()
    with _DB():
        seed("old-run", now - 60 * DAY)
        run_labels.record([step("old-run", {"story": "S-1"}, at=now - 60 * DAY)])
        store.prune(30, now=now, archived={"old-run"})
        assert not store.has_run_rows("old-run")
        assert _found("S-1") == ["old-run"]
    with _DB():
        seed("old-run", now - 60 * DAY)
        run_labels.record([step("old-run", {"story": "S-1"}, at=now - 60 * DAY)])
        assert purge.purge(30, now=now).runs == ["old-run"]
        assert _found("S-1") == []


def test_history_carries_labels_and_places_and_names_the_ended_runs_its_window_leaves_out():
    now = time.time()
    with _DB():
        seed("recent", now - 2 * DAY)
        seed("aged", now - 40 * DAY)
        run_labels.record([worked("recent", {"story": "S-1"}), worked("aged", {"story": "S-2"})])
        refresh(now)
        window = labelled_history.listing(set(), now)
        everything = labelled_history.listing(set(), now, archives=True)
    assert [(run["run_id"], run["labels"], run["places"]) for run in window["runs"]] == [("recent", [["story", "S-1"]], ["acme@epic/A-1"])]
    assert [(run["run_id"], run["labels"]) for run in window["older"]] == [("aged", [["story", "S-2"]])]
    assert [run["run_id"] for run in everything["runs"]] == ["recent", "aged"]
    assert everything["older"] == []


def test_steps_sent_to_the_receiver_are_indexed_and_a_live_row_carries_what_its_run_works_on():
    with _TelemetryEnv():
        client = _hermetic_client()
        try:
            body = _trace_request(
                [{"name": "sort", "node": "sort", "labels": {"workhorse.label.parcel": "BOX-9"}}],
                {"run_id": "r-live", "workflow": "post-office", "repo": "acme", "branch": "main"},
            )
            assert client.post("/v1/traces", content=body, headers={"content-type": "application/x-protobuf"}).status_code == 200
            assert _found("BOX-9") == ["r-live"]
            asyncio.run(until(lambda: bool(state.RUNS["r-live"].worked), "the labels of the live run being read"))
            row = projection.run_row(state.upsert_workflow("c-1", name="post", run_id="r-live"), state.RUNS["r-live"])
        finally:
            client.__exit__(None, None, None)
    assert (row["labels"], row["places"]) == ([["parcel", "BOX-9"]], ["acme@main"])
