"""Doubles and the `dispatching` fixture the dispatch queue tests share."""
from __future__ import annotations

import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import _catalog_support as cat
import pytest

from groom import dispatch, dispatch_ledger, state, store

WAIT_S = 30.0
FAKE_PROC_LIFETIME_S = 120.0

FAKES: list[FakeProc] = []


class FakeProc:
    """A process that ends when the test says so, and never before."""

    def __init__(self, pid: int = 4242, code: int = 0) -> None:
        self.pid = pid
        self.code = code
        self.done = threading.Event()
        FAKES.append(self)

    def wait(self) -> int:
        self.done.wait(FAKE_PROC_LIFETIME_S)
        return self.code


Configure = Callable[..., None]


@pytest.fixture
def dispatching(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Configure]:
    """A groom whose database, config and installed workflows are this test's own."""

    def _configure(*workflows: str, **caps: int) -> None:
        monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
        monkeypatch.setenv("STABLEMATE_CONFIG", str(tmp_path / "config.toml"))
        cat.write_concurrency(tmp_path, **caps)
        cat.install(monkeypatch, *(cat.entry(name, cat.param("plan")) for name in workflows))
        store.reset()
        dispatch.reset()

    yield _configure
    for _ in range(3):
        for proc in FAKES:
            proc.done.set()
        FAKES.clear()
        for thread in threading.enumerate():
            if thread.name.startswith("dispatch-own-"):
                thread.join(WAIT_S)
    state.RUNS.clear()
    store.reset()
    dispatch.reset()


def wait_for(predicate: Callable[[], bool], what: str) -> None:
    """Spin until the owning thread has done its work, or say what never happened."""
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError(f"timed out waiting for {what}")


def sleeper() -> subprocess.Popen[bytes]:
    """A process of its own group, so the whole group can be signalled like a real one."""
    return subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True
    )


def status_of(item_id: str) -> str:
    row = dispatch_ledger.dispatch_get(item_id)
    assert row is not None
    return row["status"]


def enqueue_one(workflow: str, tmp_path: Path, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return dispatch.enqueue(workflow, params or {}, str(tmp_path))


def launching(monkeypatch: pytest.MonkeyPatch, procs: list[FakeProc]) -> list[str]:
    calls: list[str] = []

    def _launch(item_id: str, command: str, flow: str, launch_dir: str, params: dict[str, Any]) -> FakeProc:
        calls.append(item_id)
        return procs[len(calls) - 1]

    monkeypatch.setattr(dispatch, "_launch", _launch)
    return calls


