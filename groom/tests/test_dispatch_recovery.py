from __future__ import annotations

import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from workhorse.runner.process import ProcessSupervisor

from groom import dispatch, dispatch_ledger, store

WAIT_S = 3.0


def _write_config(tmp_path: Path, queues: dict[str, dict[str, Any]]) -> None:
    lines: list[str] = []
    for name, opts in queues.items():
        lines.append(f"[groom.dispatch.{name}]")
        lines.append(f'command = "{opts["command"]}"')
        if "concurrency" in opts:
            lines.append(f"concurrency = {opts['concurrency']}")
    (tmp_path / "config.toml").write_text("\n".join(lines) + "\n")


def _write_worker_script(tmp_path: Path) -> Path:
    script = tmp_path / "fake-worker"
    script.write_text(
        f"#!{sys.executable}\n"
        "import json, pathlib, sys, time\n"
        "args = sys.argv[1:]\n"
        "params = json.loads(args[args.index('--params') + 1])\n"
        "run_id = args[args.index('--run-id') + 1]\n"
        "if 'gate' in params:\n"
        "    gate = pathlib.Path(params['gate'])\n"
        "    deadline = time.monotonic() + 15.0\n"
        "    while not gate.exists() and time.monotonic() < deadline:\n"
        "        time.sleep(0.02)\n"
        "if 'stamp' in params:\n"
        "    pathlib.Path(params['stamp']).write_text(run_id)\n"
        "raise SystemExit(int(params.get('code', 0)))\n"
    )
    script.chmod(0o755)
    return script


@pytest.fixture
def isolated_dispatch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., Path]]:
    monkeypatch.setattr(dispatch, "ProcessSupervisor", ProcessSupervisor)

    def _configure(**queues: dict[str, Any]) -> Path:
        monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
        monkeypatch.setenv("STABLEMATE_CONFIG", str(tmp_path / "config.toml"))
        _write_config(tmp_path, queues)
        store.reset()
        dispatch.reset()
        return tmp_path

    yield _configure
    dispatch.reset()
    for thread in threading.enumerate():
        if thread.name.startswith(("dispatch-own-", "dispatch-orphan-")):
            thread.join(WAIT_S)
    store.reset()


def _await(predicate: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError(f"timed out waiting for {what}")


def _row(item_id: str) -> dict[str, Any]:
    found = dispatch_ledger.dispatch_get(item_id)
    assert found is not None
    return found


def _spawn_before_restart(item_id: str, queue: str, command: str, params: dict[str, Any]) -> subprocess.Popen[str]:
    dispatch_ledger.dispatch_enqueue(item_id, queue=queue, command=command, params=params)
    proc = dispatch._launch(item_id, command, params)
    dispatch_ledger.dispatch_start(item_id, run_id=item_id, pid=proc.pid)
    return proc


def test_alive_orphan_exiting_zero_after_restart_marks_done_and_drains_next_item(
    isolated_dispatch: Callable[..., Path],
) -> None:
    worker = _write_worker_script(isolated_dispatch())
    tmp_path = isolated_dispatch(q=dict(command=str(worker), concurrency=1))
    gate = tmp_path / "release-first"
    second_stamp = tmp_path / "second-ran"

    proc = _spawn_before_restart("first", "q", str(worker), {"gate": str(gate), "code": 0})
    dispatch_ledger.dispatch_enqueue("second", queue="q", command=str(worker), params={"stamp": str(second_stamp), "code": 0})
    try:
        store.reset()
        dispatch.reset()
        assert dispatch.recover_orphans() == 0
        assert _row("first")["status"] == dispatch_ledger.DISPATCH_RUNNING
        assert _row("second")["status"] == dispatch_ledger.DISPATCH_PENDING

        gate.write_text("go")
        _await(lambda: _row("first")["status"] == dispatch_ledger.DISPATCH_DONE, "alive orphan to finish as done")
        assert _row("first")["exit_code"] == 0
        _await(lambda: _row("second")["status"] == dispatch_ledger.DISPATCH_DONE, "pending item to drain after orphan")
        assert second_stamp.read_text() == "second"
    finally:
        proc.wait(timeout=WAIT_S)


def test_alive_orphan_exiting_nonzero_after_restart_marks_failed_and_drains_next_item(
    isolated_dispatch: Callable[..., Path],
) -> None:
    worker = _write_worker_script(isolated_dispatch())
    tmp_path = isolated_dispatch(q=dict(command=str(worker), concurrency=1))
    gate = tmp_path / "release-failing"
    second_stamp = tmp_path / "second-after-fail"

    proc = _spawn_before_restart("first", "q", str(worker), {"gate": str(gate), "code": 3})
    dispatch_ledger.dispatch_enqueue("second", queue="q", command=str(worker), params={"stamp": str(second_stamp), "code": 0})
    try:
        store.reset()
        dispatch.reset()
        assert dispatch.recover_orphans() == 0

        gate.write_text("go")
        _await(lambda: _row("first")["status"] == dispatch_ledger.DISPATCH_FAILED, "failing orphan to finish as failed")
        assert _row("first")["exit_code"] == 3
        _await(lambda: _row("second")["status"] == dispatch_ledger.DISPATCH_DONE, "pending item to drain after failed orphan")
        assert second_stamp.read_text() == "second"
    finally:
        proc.wait(timeout=WAIT_S)


def test_orphan_that_finished_while_groom_was_down_preserves_exit_and_drains_pending(
    isolated_dispatch: Callable[..., Path],
) -> None:
    worker = _write_worker_script(isolated_dispatch())
    tmp_path = isolated_dispatch(q=dict(command=str(worker), concurrency=1))
    gate = tmp_path / "finish-while-down"
    second_stamp = tmp_path / "second-after-down"

    dispatch_ledger.dispatch_enqueue("first", queue="q", command=str(worker), params={"gate": str(gate), "code": 0})
    proc = dispatch._launch("first", str(worker), {"gate": str(gate), "code": 0})
    dispatch_ledger.dispatch_start("first", run_id="first", pid=proc.pid)
    dispatch_ledger.dispatch_enqueue("second", queue="q", command=str(worker), params={"stamp": str(second_stamp), "code": 0})

    gate.write_text("go")
    assert proc.wait(timeout=WAIT_S) == 0

    store.reset()
    dispatch.reset()
    assert dispatch.recover_orphans() == 1
    assert _row("first")["status"] == dispatch_ledger.DISPATCH_DONE
    assert _row("first")["exit_code"] == 0
    _await(lambda: _row("second")["status"] == dispatch_ledger.DISPATCH_DONE, "pending item to drain on boot recovery")
    assert second_stamp.read_text() == "second"


def test_boot_recovery_drains_pending_items_left_behind_with_no_running_orphan(
    isolated_dispatch: Callable[..., Path],
) -> None:
    worker = _write_worker_script(isolated_dispatch())
    tmp_path = isolated_dispatch(q=dict(command=str(worker), concurrency=1))
    stamp = tmp_path / "stranded-pending"

    dispatch_ledger.dispatch_enqueue(
        "stranded",
        queue="q",
        command=str(worker),
        params={"stamp": str(stamp), "code": 0},
    )

    store.reset()
    dispatch.reset()
    assert dispatch.recover_orphans() == 0
    _await(lambda: _row("stranded")["status"] == dispatch_ledger.DISPATCH_DONE, "stranded pending item to launch on boot")
    assert stamp.read_text() == "stranded"


def test_stop_on_unseeded_orphan_does_not_inflate_queue_concurrency(
    isolated_dispatch: Callable[..., Path],
) -> None:
    isolated_dispatch(q=dict(command="workhorse-loop-runner", concurrency=1))
    sleeper = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        start_new_session=True,
    )
    try:
        dispatch_ledger.dispatch_enqueue("orphan", queue="q", command="workhorse-loop-runner", params={})
        dispatch_ledger.dispatch_start("orphan", run_id="orphan", pid=sleeper.pid)

        store.reset()
        dispatch.reset()
        assert dispatch.stop("orphan") is True
        assert sleeper.wait(timeout=WAIT_S) != 0

        assert dispatch._slot("q", 1).acquire(blocking=False) is True
        assert dispatch._slot("q", 1).acquire(blocking=False) is False
    finally:
        if sleeper.poll() is None:
            sleeper.kill()
            sleeper.wait(timeout=WAIT_S)
