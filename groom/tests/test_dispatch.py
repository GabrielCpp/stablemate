"""groom's dispatch queues: one per installed workflow, started at its own concurrency."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import _catalog_support as cat
import pytest
from _dispatch_queue_support import (
    WAIT_S,
    Configure,
    FakeProc,
    enqueue_one,
    launching,
    sleeper,
    status_of,
    wait_for,
)

from groom import dispatch, dispatch_ledger, state
from groom.models import RunTelemetry


def test_unknown_workflow_raises_rather_than_being_minted(dispatching: Configure, tmp_path: Path):
    dispatching()
    with pytest.raises(dispatch.UnknownWorkflow):
        enqueue_one("no-such-workflow", tmp_path)


def test_enqueue_refuses_an_undeclared_param_by_name_and_queues_nothing(
    dispatching: Configure, tmp_path: Path
):
    dispatching("q")
    with pytest.raises(dispatch.InvalidParams) as refused:
        enqueue_one("q", tmp_path, {"plan": "a", "colour": "x"})
    assert refused.value.unknown == ["colour"]
    assert "colour" in str(refused.value)
    assert dispatch_ledger.dispatch_list("q") == []


def test_enqueue_refuses_a_missing_required_param_by_name(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching()
    cat.install(monkeypatch, cat.entry("q", cat.param("epic", required=True), cat.param("note")))
    with pytest.raises(dispatch.InvalidParams) as refused:
        enqueue_one("q", tmp_path, {"note": "x"})
    assert refused.value.missing == ["epic"]
    assert "epic" in str(refused.value)
    assert dispatch_ledger.dispatch_list("q") == []


def test_enqueue_refuses_a_launch_dir_that_is_not_a_directory(dispatching: Configure, tmp_path: Path):
    dispatching("q")
    with pytest.raises(dispatch.InvalidLaunchDir):
        dispatch.enqueue("q", {}, str(tmp_path / "nowhere"))
    assert dispatch_ledger.dispatch_list("q") == []


def test_enqueue_returns_the_row_with_the_run_id_the_item_id_names(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching("q")
    launching(monkeypatch, [FakeProc()])
    item = enqueue_one("q", tmp_path, {"plan": "p.md"})
    assert item["run_id"] == item["item_id"]
    assert item["params"] == {"plan": "p.md"}
    assert item["launch_dir"] == str(tmp_path)


def test_a_burst_past_capacity_runs_only_k_and_leaves_the_rest_pending(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """Five items at a workflow capped at two: two `running`, three still `pending`."""
    dispatching("q", q=2)
    procs = [FakeProc(pid=100 + i) for i in range(5)]
    calls = launching(monkeypatch, procs)
    ids = [enqueue_one("q", tmp_path)["item_id"] for _ in range(5)]

    wait_for(lambda: len(calls) == 2, "exactly two items to launch")
    rows = {row["item_id"]: row["status"] for row in dispatch_ledger.dispatch_list("q")}
    running = [i for i in ids if rows[i] == dispatch_ledger.DISPATCH_RUNNING]
    pending = [i for i in ids if rows[i] == dispatch_ledger.DISPATCH_PENDING]
    assert (len(running), len(pending)) == (2, 3)

    procs[0].done.set()
    wait_for(lambda: len(calls) == 3, "a third item to launch once a slot frees")
    for proc in procs[1:]:
        proc.done.set()
    wait_for(
        lambda: all(
            row["status"] in (dispatch_ledger.DISPATCH_DONE, dispatch_ledger.DISPATCH_FAILED)
            or row["item_id"] == ids[0]
            for row in dispatch_ledger.dispatch_list("q")
        ),
        "every launched item to finish",
    )


def test_two_workflows_are_independent(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """One workflow at capacity does not block the other."""
    dispatching("a", "b")
    procs = [FakeProc(pid=1), FakeProc(pid=2)]
    launched = launching(monkeypatch, procs)
    item_a = enqueue_one("a", tmp_path)
    item_b = enqueue_one("b", tmp_path)

    wait_for(lambda: len(launched) == 2, "both workflows to launch independently")
    assert status_of(item_a["item_id"]) == dispatch_ledger.DISPATCH_RUNNING
    assert status_of(item_b["item_id"]) == dispatch_ledger.DISPATCH_RUNNING

    for proc in procs:
        proc.done.set()


def test_concurrency_raised_in_config_starts_the_next_item_without_restart(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching("q")
    procs = [FakeProc(pid=1), FakeProc(pid=2)]
    calls = launching(monkeypatch, procs)
    first = enqueue_one("q", tmp_path)
    second = enqueue_one("q", tmp_path)
    assert status_of(first["item_id"]) == dispatch_ledger.DISPATCH_RUNNING
    assert status_of(second["item_id"]) == dispatch_ledger.DISPATCH_PENDING

    cat.write_concurrency(tmp_path, q=2)
    third = enqueue_one("q", tmp_path)

    wait_for(lambda: len(calls) == 2, "the raised concurrency to start the next item")
    assert status_of(second["item_id"]) == dispatch_ledger.DISPATCH_RUNNING
    assert status_of(third["item_id"]) == dispatch_ledger.DISPATCH_PENDING


def test_drain_all_starts_a_pending_item_after_concurrency_rises(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching("q")
    procs = [FakeProc(pid=1), FakeProc(pid=2)]
    calls = launching(monkeypatch, procs)
    enqueue_one("q", tmp_path)
    waiting = enqueue_one("q", tmp_path)
    dispatch.drain_all()
    assert status_of(waiting["item_id"]) == dispatch_ledger.DISPATCH_PENDING

    cat.write_concurrency(tmp_path, q=2)
    dispatch.drain_all()

    assert len(calls) == 2
    assert status_of(waiting["item_id"]) == dispatch_ledger.DISPATCH_RUNNING


def test_launch_runs_the_queue_flow_in_the_items_launch_dir_without_worktree(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching("q")
    captured: dict[str, Any] = {}

    class _FakeSupervisor:
        def spawn(self, argv: list[str], *_args: Any, **kwargs: Any) -> FakeProc:
            captured.update(argv=argv, cwd=kwargs["cwd"])
            return FakeProc()

    monkeypatch.setattr(dispatch, "ProcessSupervisor", _FakeSupervisor)
    dispatch._launch("item1", "workhorse-okf-book", "catch_up", str(tmp_path), {"services": ["services.a"]})

    argv = captured["argv"]
    assert argv[argv.index("workhorse-okf-book") + 1 : argv.index("--params")] == ["run", "catch_up"]
    assert json.loads(argv[argv.index("--params") + 1]) == {"services": ["services.a"]}
    assert argv[argv.index("--run-id") + 1] == "item1"
    assert "--worktree" not in argv
    assert "--cli" not in argv
    assert captured["cwd"] == str(tmp_path)


def test_launch_of_the_entry_flow_names_no_flow(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching("q")
    captured: dict[str, Any] = {}

    class _FakeSupervisor:
        def spawn(self, argv: list[str], *_args: Any, **_kwargs: Any) -> FakeProc:
            captured["argv"] = argv
            return FakeProc()

    monkeypatch.setattr(dispatch, "ProcessSupervisor", _FakeSupervisor)
    dispatch._launch("item1", "workhorse-coder", "default", str(tmp_path), {})
    argv = captured["argv"]
    assert argv[argv.index("workhorse-coder") + 1] == "run"
    assert argv[argv.index("run") + 1] == "--params"


def test_cancel_drops_the_pending_item(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """A workflow at capacity: the item behind it is deleted before its turn ever comes."""
    dispatching("q")
    holder = FakeProc(pid=1)
    launching(monkeypatch, [holder])

    first = enqueue_one("q", tmp_path)
    second = enqueue_one("q", tmp_path)
    assert status_of(second["item_id"]) == dispatch_ledger.DISPATCH_PENDING

    assert dispatch.cancel_pending(second["item_id"], "q") is True
    assert dispatch_ledger.dispatch_get(second["item_id"]) is None
    assert dispatch.cancel_pending(first["item_id"], "q") is False

    holder.done.set()
    wait_for(
        lambda: status_of(first["item_id"]) != dispatch_ledger.DISPATCH_RUNNING,
        "the running item to finish",
    )
    assert dispatch_ledger.dispatch_get(second["item_id"]) is None


def test_cancel_refuses_an_item_it_does_not_hold_by_name(dispatching: Configure, tmp_path: Path):
    dispatching("q", "other")
    with pytest.raises(dispatch.UnknownItem) as refused:
        dispatch.cancel_pending("ghost", "q")
    assert "ghost" in str(refused.value)


def test_stop_sends_sigint_and_leaves_the_row_to_its_owner(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """A run reads SIGINT as an interruption it records. Stop writes no row: the thread that waits on the process does."""
    dispatching("q")
    marker = tmp_path / "signal"
    ready = tmp_path / "ready"
    code = (
        "import pathlib, signal, sys, time\n"
        f"signal.signal(signal.SIGINT, lambda *_: (pathlib.Path({str(marker)!r}).write_text('INT'), sys.exit(130)))\n"
        f"signal.signal(signal.SIGTERM, lambda *_: (pathlib.Path({str(marker)!r}).write_text('TERM'), sys.exit(0)))\n"
        f"pathlib.Path({str(ready)!r}).write_text('up')\n"
        "time.sleep(60)\n"
    )
    proc = subprocess.Popen([sys.executable, "-c", code], start_new_session=True)
    monkeypatch.setattr(dispatch, "_launch", lambda *_args: proc)
    writers: list[str] = []
    finish = dispatch_ledger.dispatch_finish

    def _recording_finish(*args: Any, **kwargs: Any) -> bool:
        writers.append(threading.current_thread().name)
        return finish(*args, **kwargs)

    monkeypatch.setattr(dispatch_ledger, "dispatch_finish", _recording_finish)
    item = enqueue_one("q", tmp_path)
    item_id = item["item_id"]
    try:
        wait_for(ready.exists, "the child to install its handlers")
        assert dispatch.stop(item_id, "q") is True
        wait_for(lambda: status_of(item_id) != dispatch_ledger.DISPATCH_RUNNING, "the owner to record the exit")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=WAIT_S)
    assert marker.read_text() == "INT"
    row = dispatch_ledger.dispatch_get(item_id)
    assert row is not None
    assert (row["status"], row["exit_code"]) == (dispatch_ledger.DISPATCH_FAILED, 130)
    assert writers == [f"dispatch-own-{item_id}"]


def test_stop_does_not_touch_a_row_that_is_not_running(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching("q")
    holder = FakeProc(pid=1)
    launching(monkeypatch, [holder])
    first = enqueue_one("q", tmp_path)
    second = enqueue_one("q", tmp_path)
    assert dispatch.stop(second["item_id"], "q") is False
    assert status_of(second["item_id"]) == dispatch_ledger.DISPATCH_PENDING
    holder.done.set()
    wait_for(lambda: status_of(first["item_id"]) != dispatch_ledger.DISPATCH_RUNNING, "the item to finish")
    assert dispatch.stop(first["item_id"], "q") is False


def test_stop_refuses_an_item_of_another_workflow(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    dispatching("q", "other")
    holder = FakeProc(pid=os.getpid())
    launching(monkeypatch, [holder])
    item = enqueue_one("q", tmp_path)
    with pytest.raises(dispatch.UnknownItem) as refused:
        dispatch.stop(item["item_id"], "other")
    assert item["item_id"] in str(refused.value)
    assert "other" in str(refused.value)
    assert status_of(item["item_id"]) == dispatch_ledger.DISPATCH_RUNNING


def test_stopped_item_reads_interrupted_from_its_run(dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    dispatching("q")
    holder = FakeProc(pid=os.getpid(), code=130)
    launching(monkeypatch, [holder])
    item = enqueue_one("q", tmp_path)
    now = time.time()
    state.RUNS[item["item_id"]] = RunTelemetry(
        run_id=item["item_id"],
        first_seen_ts=now - 30,
        last_beat_ts=now - 1,
        terminal="interrupted",
        terminal_ts=now - 1,
    )
    holder.done.set()
    wait_for(lambda: status_of(item["item_id"]) == dispatch_ledger.DISPATCH_FAILED, "the owner to record the exit")

    row = next(each for each in dispatch.items("q") if each["item_id"] == item["item_id"])
    assert row["state"] == "interrupted"


def test_an_item_without_telemetry_reads_its_process(dispatching: Configure, tmp_path: Path):
    dispatching("q")
    dispatch_ledger.dispatch_enqueue("p", queue="q", command="c")
    dispatch_ledger.dispatch_enqueue("r", queue="q", command="c")
    dispatch_ledger.dispatch_start("r", run_id="r", pid=os.getpid())
    dispatch_ledger.dispatch_enqueue("d", queue="q", command="c")
    dispatch_ledger.dispatch_start("d", run_id="d", pid=1)
    dispatch_ledger.dispatch_finish("d", status=dispatch_ledger.DISPATCH_DONE, exit_code=0)
    dispatch_ledger.dispatch_enqueue("f", queue="q", command="c")
    dispatch_ledger.dispatch_start("f", run_id="f", pid=1)
    dispatch_ledger.dispatch_finish("f", status=dispatch_ledger.DISPATCH_FAILED, exit_code=2)

    states = {row["item_id"]: row["state"] for row in dispatch.items("q")}

    assert states == {"p": "pending", "r": "running", "d": "done", "f": "failed"}


def test_a_stopped_item_reads_interrupted_after_a_restart_lost_its_telemetry(dispatching: Configure):
    dispatching("q")
    dispatch_ledger.dispatch_enqueue("s", queue="q", command="c")
    dispatch_ledger.dispatch_start("s", run_id="s", pid=1)
    dispatch_ledger.dispatch_finish("s", status=dispatch_ledger.DISPATCH_FAILED, exit_code=130)

    states = {row["item_id"]: row["state"] for row in dispatch.items("q")}

    assert states == {"s": "interrupted"}


def test_boot_recovery_leaves_an_alive_item_running_and_fails_a_dead_one(dispatching: Configure):
    """Alive: the row stays `running` under an orphan watcher. Dead without a receipt: `failed`."""
    dispatching()
    alive = sleeper()
    dead = subprocess.Popen([sys.executable, "-c", ""])
    dead.wait(timeout=WAIT_S)
    try:
        dispatch_ledger.dispatch_enqueue("i1", queue="q", command="workhorse-loop-runner", params={})
        dispatch_ledger.dispatch_start("i1", run_id="i1", pid=alive.pid)
        dispatch_ledger.dispatch_enqueue("i2", queue="q", command="workhorse-loop-runner", params={})
        dispatch_ledger.dispatch_start("i2", run_id="i2", pid=dead.pid)

        assert dispatch.recover_orphans() == 1

        assert status_of("i1") == dispatch_ledger.DISPATCH_RUNNING
        assert status_of("i2") == dispatch_ledger.DISPATCH_FAILED
    finally:
        alive.kill()
        alive.wait(timeout=WAIT_S)


def test_boot_recovery_counts_an_alive_orphan_against_the_cap(
    dispatching: Configure, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """An alive orphan left `running` still holds a slot, so a fresh process must not hand out the full concurrency on top of it."""
    dispatching("q", q=2)
    alive = sleeper()
    try:
        dispatch_ledger.dispatch_enqueue("orphan", queue="q", command="workhorse-q", params={})
        dispatch_ledger.dispatch_start("orphan", run_id="orphan", pid=alive.pid)
        assert dispatch.recover_orphans() == 0

        procs = [FakeProc(pid=200 + i) for i in range(2)]
        calls = launching(monkeypatch, procs)
        ids = [enqueue_one("q", tmp_path)["item_id"] for _ in range(2)]

        wait_for(lambda: len(calls) == 1, "only one new item to launch alongside the orphan")
        rows = {row["item_id"]: row["status"] for row in dispatch_ledger.dispatch_list("q")}
        assert sorted(rows[i] for i in ids) == [dispatch_ledger.DISPATCH_PENDING, dispatch_ledger.DISPATCH_RUNNING]

        procs[0].done.set()
    finally:
        alive.kill()
        alive.wait(timeout=WAIT_S)
